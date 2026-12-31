"""
Deterministic AST parser for Python files.

Extracts typed nodes (functions, classes, imports, lambdas, comprehensions) and edges
(calls, imports, inheritance, containment) from source code without relying on vector
embeddings or LLMs.
"""
import ast
import hashlib
import os
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, field

from app.models.graph import GraphNode, GraphEdge


@dataclass
class ParseResult:
    nodes: list[GraphNode] = field(default_factory=list)
    edges: list[GraphEdge] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


class PythonASTParser:
    """Parse Python source files into a knowledge graph using AST."""

    NODE_TYPES = {
        "function": "function",
        "class": "class",
        "import": "import",
        "import_from": "import_from",
        "module": "module",
        "lambda": "lambda",
        "listcomp": "listcomp",
        "setcomp": "setcomp",
        "dictcomp": "dictcomp",
        "genexp": "genexp",
        "try": "try",
        "with": "with",
    }

    EDGE_TYPES = {
        "calls": "calls",
        "imports": "imports",
        "inherits": "inherits",
        "contains": "contains",
        "references": "references",
    }

    def __init__(self, root_path: str):
        self.root_path = Path(root_path).resolve()
        self.result = ParseResult()
        self._node_map: dict[str, GraphNode] = {}  # qualified name -> node
        self._current_module: Optional[GraphNode] = None
        self._current_class: Optional[GraphNode] = None
        self._current_container_class: Optional[GraphNode] = None  # For super() calls
        self._import_aliases: dict[str, str] = {}  # alias -> full name

    def _make_id(self, *parts: str) -> str:
        """Generate deterministic ID from parts."""
        content = "|".join(parts)
        return hashlib.sha256(content.encode()).hexdigest()[:16]

    def _rel_path(self, path: Path) -> str:
        """Get path relative to root."""
        try:
            return str(path.relative_to(self.root_path))
        except ValueError:
            return str(path)

    def _add_node(
        self,
        node_type: str,
        name: str,
        file_path: str,
        line_start: int,
        line_end: int,
        metadata: dict | None = None,
        qualified_name: str | None = None,
    ) -> GraphNode:
        """Create and register a node."""
        node_id = self._make_id(file_path, node_type, name, str(line_start))
        node = GraphNode(
            id=node_id,
            type=node_type,
            name=name,
            file_path=file_path,
            line_start=line_start,
            line_end=line_end,
            node_metadata=metadata or {},
        )
        self.result.nodes.append(node)
        if qualified_name:
            self._node_map[qualified_name] = node
        return node

    def _add_edge(
        self,
        source: GraphNode,
        target: GraphNode,
        edge_type: str,
        metadata: dict | None = None,
    ) -> None:
        """Create an edge between two nodes."""
        edge_id = self._make_id(source.id, target.id, edge_type)
        edge = GraphEdge(
            id=edge_id,
            source_id=source.id,
            target_id=target.id,
            type=edge_type,
            edge_metadata=metadata or {},
        )
        self.result.edges.append(edge)

    def parse_file(self, file_path: Path) -> ParseResult:
        """Parse a single Python file."""
        rel_path = self._rel_path(file_path)
        try:
            source = file_path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(file_path))
        except SyntaxError as e:
            self.result.errors.append(f"{rel_path}:{e.lineno}: Syntax error: {e.msg}")
            return self.result
        except Exception as e:
            self.result.errors.append(f"{rel_path}: Failed to read/parse: {e}")
            return self.result

        # Create module node
        module_name = rel_path.replace("/", ".").replace(".py", "")
        self._current_module = self._add_node(
            node_type="module",
            name=module_name,
            file_path=rel_path,
            line_start=1,
            line_end=len(source.splitlines()),
            qualified_name=module_name,
        )

        # Visit the AST
        self._import_aliases = {}
        self._visit(tree)

        return self.result

    def _visit(self, node: ast.AST) -> None:
        """Dispatch to appropriate visitor method."""
        method_name = f"_visit_{node.__class__.__name__}"
        visitor = getattr(self, method_name, self._generic_visit)
        visitor(node)

    def _generic_visit(self, node: ast.AST) -> None:
        """Default visitor - recurse into children."""
        for child in ast.iter_child_nodes(node):
            self._visit(child)

    def _visit_Module(self, node: ast.Module) -> None:
        for child in node.body:
            self._visit(child)

    def _visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        self._visit_function(node, is_async=False)

    def _visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        self._visit_function(node, is_async=True)

    def _visit_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef, is_async: bool) -> None:
        qualified_name = self._get_qualified_name(node.name)
        func_node = self._add_node(
            node_type="function",
            name=node.name,
            file_path=self._current_module.file_path if self._current_module else "",
            line_start=node.lineno,
            line_end=node.end_lineno or node.lineno,
            metadata={
                "is_async": is_async,
                "args": [arg.arg for arg in node.args.args],
                "returns": ast.unparse(node.returns) if node.returns else None,
                "decorators": [ast.unparse(d) for d in node.decorator_list],
            },
            qualified_name=qualified_name,
        )

        # Edge: module/class contains function
        container = self._current_class or self._current_module
        if container:
            self._add_edge(container, func_node, "contains")

        # Visit function body for calls
        old_class = self._current_class
        self._current_class = func_node  # Track for nested functions
        for child in node.body:
            self._visit(child)
        self._current_class = old_class

    def _visit_ClassDef(self, node: ast.ClassDef) -> None:
        qualified_name = self._get_qualified_name(node.name)
        class_node = self._add_node(
            node_type="class",
            name=node.name,
            file_path=self._current_module.file_path if self._current_module else "",
            line_start=node.lineno,
            line_end=node.end_lineno or node.lineno,
            metadata={
                "bases": [ast.unparse(b) for b in node.bases],
                "decorators": [ast.unparse(d) for d in node.decorator_list],
                "keywords": [ast.unparse(k) for k in node.keywords],
            },
            qualified_name=qualified_name,
        )

        # Edge: module contains class
        if self._current_module:
            self._add_edge(self._current_module, class_node, "contains")

        # Edges: inheritance
        for base in node.bases:
            base_name = ast.unparse(base)
            # Try to find the base class in our node map
            # First try qualified name (module.Class), then just class name
            base_node = self._node_map.get(base_name) or self._node_map.get(
                base_name.split(".")[-1]
            )
            # Also try with current module prefix
            if not base_node and self._current_module:
                qualified_base = f"{self._current_module.name}.{base_name}"
                base_node = self._node_map.get(qualified_base) or self._node_map.get(
                    qualified_base.split(".")[-1]
                )
            if base_node:
                self._add_edge(class_node, base_node, "inherits", {"base": base_name})

        old_class = self._current_class
        old_container_class = self._current_container_class
        self._current_class = class_node
        self._current_container_class = class_node
        for child in node.body:
            self._visit(child)
        self._current_class = old_class
        self._current_container_class = old_container_class

    def _visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            import_name = alias.name
            alias_name = alias.asname or alias.name.split(".")[-1]
            self._import_aliases[alias_name] = import_name

            import_node = self._add_node(
                node_type="import",
                name=alias_name,
                file_path=self._current_module.file_path if self._current_module else "",
                line_start=node.lineno,
                line_end=node.end_lineno or node.lineno,
                metadata={
                    "full_name": import_name,
                    "alias": alias.asname,
                },
                qualified_name=f"{self._current_module.name}.{alias_name}" if self._current_module else alias_name,
            )

            if self._current_module:
                self._add_edge(self._current_module, import_node, "contains")
                self._add_edge(self._current_module, import_node, "imports", {"import": import_name})

    def _visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        module = node.module or ""
        level = node.level  # 0 = absolute, >0 = relative

        for alias in node.names:
            import_name = f"{module}.{alias.name}" if module else alias.name
            if level > 0:
                # Relative import - resolve relative to current module
                if self._current_module:
                    parts = self._current_module.name.split(".")
                    base = ".".join(parts[:-level]) if level <= len(parts) else ""
                    import_name = f"{base}.{module}.{alias.name}" if module and base else f"{base}.{alias.name}" if base else f"{'.' * level}{module}.{alias.name}"
            alias_name = alias.asname or alias.name
            self._import_aliases[alias_name] = import_name

            import_node = self._add_node(
                node_type="import_from",
                name=alias_name,
                file_path=self._current_module.file_path if self._current_module else "",
                line_start=node.lineno,
                line_end=node.end_lineno or node.lineno,
                metadata={
                    "full_name": import_name,
                    "module": module,
                    "level": level,
                    "alias": alias.asname,
                },
                qualified_name=f"{self._current_module.name}.{alias_name}" if self._current_module else alias_name,
            )

            if self._current_module:
                self._add_edge(self._current_module, import_node, "contains")
                self._add_edge(self._current_module, import_node, "imports", {"import": import_name, "from": module, "level": level})

    def _visit_Call(self, node: ast.Call) -> None:
        """Extract function calls."""
        caller = self._current_class or self._current_module
        if not caller:
            self._generic_visit(node)
            return

        if isinstance(node.func, ast.Name):
            func_name = node.func.id
            # Try to find the called function/class
            # Check qualified name first, then simple name
            target = self._node_map.get(func_name)
            if not target and self._current_module:
                target = self._node_map.get(f"{self._current_module.name}.{func_name}")
            if not target:
                target = self._node_map.get(func_name.split(".")[-1])
            if target and target.type in ("function", "class"):
                self._add_edge(caller, target, "calls", {"function": func_name})

        elif isinstance(node.func, ast.Attribute):
            attr_name = node.func.attr
            
            # Check for super() call: super().method()
            if (isinstance(node.func.value, ast.Call) and
                isinstance(node.func.value.func, ast.Name) and
                node.func.value.func.id == "super"):
                # This is a super() call - find method in parent class(es)
                if self._current_container_class and self._current_container_class.type == "class" and self._current_module:
                    # Get parent class names from current class metadata
                    bases = self._current_container_class.node_metadata.get("bases", [])
                    for base in bases:
                        # Try qualified name: module.ParentClass.method
                        qualified_method = f"{self._current_module.name}.{base}.{attr_name}"
                        target = self._node_map.get(qualified_method)
                        if not target:
                            # Try just ParentClass.method
                            target = self._node_map.get(f"{base}.{attr_name}")
                        if not target:
                            # Try just method name
                            target = self._node_map.get(attr_name)
                        if target and target.type == "function":
                            self._add_edge(caller, target, "calls", {"method": attr_name, "super": True})
                            break
            else:
                # Regular method call: obj.method()
                target = None
                if self._current_class and self._current_class.type == "class":
                    qualified_method = f"{self._current_module.name}.{self._current_class.name}.{attr_name}" if self._current_module else f"{self._current_class.name}.{attr_name}"
                    target = self._node_map.get(qualified_method)
                if not target:
                    target = self._node_map.get(attr_name)
                if target and target.type == "function":
                    self._add_edge(caller, target, "calls", {"method": attr_name})


        self._generic_visit(node)

    def _visit_Name(self, node: ast.Name) -> None:
        """Track variable references (limited)."""
        self._generic_visit(node)

    def _visit_Lambda(self, node: ast.Lambda) -> None:
        """Extract lambda functions."""
        container = self._current_class or self._current_module
        if not container:
            self._generic_visit(node)
            return

        # Create a name for the lambda based on context
        lambda_name = f"<lambda:{node.lineno}>"
        qualified_name = self._get_qualified_name(lambda_name)

        lambda_node = self._add_node(
            node_type="lambda",
            name=lambda_name,
            file_path=self._current_module.file_path if self._current_module else "",
            line_start=node.lineno,
            line_end=node.end_lineno or node.lineno,
            metadata={
                "args": [arg.arg for arg in node.args.args],
                "returns": ast.unparse(node.body) if hasattr(node, 'body') else None,
            },
            qualified_name=qualified_name,
        )

        # Edge: container contains lambda
        self._add_edge(container, lambda_node, "contains")

        # Visit lambda body for nested calls
        old_class = self._current_class
        self._current_class = lambda_node
        self._generic_visit(node)
        self._current_class = old_class
    def _visit_ListComp(self, node: ast.ListComp) -> None:
        """Extract list comprehensions."""
        self._handle_comprehension(node, "listcomp")

    def _visit_SetComp(self, node: ast.SetComp) -> None:
        """Extract set comprehensions."""
        self._handle_comprehension(node, "setcomp")

    def _visit_DictComp(self, node: ast.DictComp) -> None:
        """Extract dict comprehensions."""
        self._handle_comprehension(node, "dictcomp")

    def _visit_GeneratorExp(self, node: ast.GeneratorExp) -> None:
        """Extract generator expressions."""
        self._handle_comprehension(node, "genexp")

    def _handle_comprehension(self, node: ast.AST, comp_type: str) -> None:
        """Extract comprehension (list, set, dict, generator)."""
        container = self._current_class or self._current_module
        if not container:
            self._generic_visit(node)
            return

        comp_name = f"<{comp_type}:{node.lineno}>"
        qualified_name = self._get_qualified_name(comp_name)

        # Get the result expression (the first part before 'for')
        result_expr = ""
        if hasattr(node, 'elt'):
            result_expr = ast.unparse(node.elt)
        elif hasattr(node, 'key') and hasattr(node, 'value'):
            result_expr = f"{ast.unparse(node.key)}: {ast.unparse(node.value)}"

        comp_node = self._add_node(
            node_type=comp_type,
            name=comp_name,
            file_path=self._current_module.file_path if self._current_module else "",
            line_start=node.lineno,
            line_end=node.end_lineno or node.lineno,
            metadata={
                "result": result_expr,
                "generators": len(node.generators),
            },
            qualified_name=qualified_name,
        )

        # Edge: container contains comprehension
        self._add_edge(container, comp_node, "contains")

        # Visit comprehension body for nested calls
        old_class = self._current_class
        self._current_class = comp_node
        self._generic_visit(node)
        self._current_class = old_class
    def _visit_Try(self, node: ast.Try) -> None:
        """Extract try/except/finally blocks."""
        container = self._current_class or self._current_module
        if not container:
            self._generic_visit(node)
            return

        try_name = f"<try:{node.lineno}>"
        qualified_name = self._get_qualified_name(try_name)

        # Collect exception types from handlers
        exception_types = []
        for handler in node.handlers:
            if handler.type:
                try:
                    exception_types.append(ast.unparse(handler.type))
                except Exception:
                    exception_types.append(str(handler.type))

        try_node = self._add_node(
            node_type="try",
            name=try_name,
            file_path=self._current_module.file_path if self._current_module else "",
            line_start=node.lineno,
            line_end=node.end_lineno or node.lineno,
            metadata={
                "handlers": len(node.handlers),
                "exception_types": exception_types,
                "has_else": len(node.orelse) > 0,
                "has_finally": len(node.finalbody) > 0,
            },
            qualified_name=qualified_name,
        )

        # Edge: container contains try block
        self._add_edge(container, try_node, "contains")

        # Visit try body, handlers, else, and finally for nested calls
        old_class = self._current_class
        self._current_class = try_node
        self._generic_visit(node)
        self._current_class = old_class

    def _visit_With(self, node: ast.With) -> None:
        """Extract with statements (context managers)."""
        container = self._current_class or self._current_module
        if not container:
            self._generic_visit(node)
            return

        with_name = f"<with:{node.lineno}>"
        qualified_name = self._get_qualified_name(with_name)

        # Collect context manager expressions
        context_managers = []
        for item in node.items:
            try:
                context_expr = ast.unparse(item.context_expr)
                if item.optional_vars:
                    context_expr += f" as {ast.unparse(item.optional_vars)}"
                context_managers.append(context_expr)
            except Exception:
                context_managers.append("<complex>")

        with_node = self._add_node(
            node_type="with",
            name=with_name,
            file_path=self._current_module.file_path if self._current_module else "",
            line_start=node.lineno,
            line_end=node.end_lineno or node.lineno,
            metadata={
                "context_managers": context_managers,
            },
            qualified_name=qualified_name,
        )

        # Edge: container contains with block
        self._add_edge(container, with_node, "contains")

        # Visit with body for nested calls
        old_class = self._current_class
        self._current_class = with_node
        self._generic_visit(node)
        self._current_class = old_class

    def _visit_AsyncWith(self, node: ast.AsyncWith) -> None:
        """Extract async with statements (async context managers)."""
        # Handle same as regular with
        self._visit_With(node)

    def _handle_comprehension(self, node: ast.AST, comp_type: str) -> None:
        """Extract comprehension (list, set, dict, generator)."""
        container = self._current_class or self._current_module
        if not container:
            self._generic_visit(node)
            return

        comp_name = f"<{comp_type}:{node.lineno}>"
        qualified_name = self._get_qualified_name(comp_name)

        # Get the result expression (the first part before 'for')
        result_expr = ""
        if hasattr(node, 'elt'):
            result_expr = ast.unparse(node.elt)
        elif hasattr(node, 'key') and hasattr(node, 'value'):
            result_expr = f"{ast.unparse(node.key)}: {ast.unparse(node.value)}"

        comp_node = self._add_node(
            node_type=comp_type,
            name=comp_name,
            file_path=self._current_module.file_path if self._current_module else "",
            line_start=node.lineno,
            line_end=node.end_lineno or node.lineno,
            metadata={
                "result": result_expr,
                "generators": len(node.generators),
            },
            qualified_name=qualified_name,
        )

        # Edge: container contains comprehension
        self._add_edge(container, comp_node, "contains")

        # Visit comprehension body for nested calls
        old_class = self._current_class
        self._current_class = comp_node
        self._generic_visit(node)
        self._current_class = old_class

    def _get_qualified_name(self, name: str) -> str:
        """Build qualified name from current context."""
        parts = []
        if self._current_module:
            parts.append(self._current_module.name)
        if self._current_class and self._current_class.type == "class":
            parts.append(self._current_class.name)
        parts.append(name)
        return ".".join(parts)


def parse_codebase(root_path: str) -> ParseResult:
    """Parse all Python files in a codebase."""
    parser = PythonASTParser(root_path)
    root = Path(root_path).resolve()

    if not root.exists():
        parser.result.errors.append(f"Path does not exist: {root_path}")
        return parser.result

    python_files = list(root.rglob("*.py"))
    parser.result.errors = []

    for py_file in python_files:
        # Skip hidden directories and __pycache__
        if any(part.startswith(".") or part == "__pycache__" for part in py_file.parts):
            continue
        parser.parse_file(py_file)

    return parser.result
"""
YAML file parser.

Extracts typed nodes (mappings, sequences, scalars) and edges
(contains) from YAML source code.
"""
import yaml
from pathlib import Path
from typing import Optional
from dataclasses import dataclass, field
from uuid import uuid4

from app.models.graph import GraphNode, GraphEdge


@dataclass
class YAMLParseResult:
    nodes: list[GraphNode] = field(default_factory=list)
    edges: list[GraphEdge] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


class YAMLParser:
    """Parse YAML files into a knowledge graph using recursive descent."""

    def __init__(self, root_path: str):
        self.root_path = root_path
        self.result: YAMLParseResult = YAMLParseResult()
        self._current_file: Optional[Path] = None
        self._nodes_by_id: dict[str, GraphNode] = {}
        self._current_module: Optional[GraphNode] = None
        self._edges: list[GraphEdge] = []

    def parse_file(self, file_path: Path) -> YAMLParseResult:
        """Parse a single YAML file."""
        self._current_file = file_path
        self.result = YAMLParseResult()
        self._nodes_by_id = {}
        self._current_module = None
        self._edges = []

        try:
            with open(file_path, "r") as f:
                content = f.read()
            data = yaml.safe_load(content)
        except yaml.YAMLError as e:
            self.result.errors.append(f"YAML error in {file_path}: {e}")
            return self.result
        except Exception as e:
            self.result.errors.append(f"Error reading {file_path}: {e}")
            return self.result

        if data is None:
            node = self._add_node(
                node_type="mapping",
                name="<empty>",
                file_path=str(file_path),
                line_start=1,
                line_end=1,
                metadata={"result": None},
                qualified_name="<empty>",
            )
            self._nodes_by_id[node.id] = node
            self._current_module = node
            return self.result

        self._extract_nodes(data, file_path, "", None)
        return self.result

    def _extract_nodes(self, data: object, file_path: Path, parent_name: str, parent_node: Optional[GraphNode]) -> None:
        """Recursively extract nodes from YAML data."""
        if isinstance(data, dict):
            self._extract_mapping(data, file_path, parent_name, parent_node)
        elif isinstance(data, list):
            self._extract_sequence(data, file_path, parent_name, parent_node)
        else:
            # Scalar value
            node = self._add_node(
                node_type="scalar",
                name=str(data)[:100],
                file_path=str(file_path),
                line_start=1,
                line_end=1,
                metadata={"result": str(data)[:200]},
                qualified_name=parent_name or "<scalar>",
            )
            if parent_node:
                self._add_edge(parent_node, node, "contains")
            self._nodes_by_id[node.id] = node

    def _extract_mapping(self, data: dict, file_path: Path, parent_name: str, parent_node: Optional[GraphNode]) -> None:
        """Extract mapping (key-value pairs) as nodes."""
        mapping_name = parent_name or "<mapping>"
        qualified_name = self._get_qualified_name(mapping_name)

        node = self._add_node(
            node_type="mapping",
            name=mapping_name,
            file_path=str(file_path),
            line_start=1,
            line_end=1,
            metadata={"result": str(list(data.keys())[:20])},
            qualified_name=qualified_name,
        )

        if parent_node:
            self._add_edge(parent_node, node, "contains")

        for key, value in data.items():
            key_str = str(key)
            qualified_key = self._get_qualified_name(key_str)

            if isinstance(value, (dict, list)):
                # Create a key node that references the nested structure
                key_node = self._add_node(
                    node_type="scalar",
                    name=key_str,
                    file_path=str(file_path),
                    line_start=1,
                    line_end=1,
                    metadata={"result": key_str},
                    qualified_name=qualified_key,
                )
                self._add_edge(node, key_node, "has_key")

                self._extract_nodes(value, file_path, qualified_key, key_node)
            else:
                key_node = self._add_node(
                    node_type="scalar",
                    name=key_str,
                    file_path=str(file_path),
                    line_start=1,
                    line_end=1,
                    metadata={"result": str(value)[:200] if value is not None else None},
                    qualified_name=qualified_key,
                )
                self._add_edge(node, key_node, "has_key")

                if value is not None:
                    self._nodes_by_id[key_node.id] = key_node

    def _extract_sequence(self, data: list, file_path: Path, parent_name: str, parent_node: Optional[GraphNode]) -> None:
        """Extract sequence (list) as nodes."""
        seq_name = parent_name or "<sequence>"
        qualified_name = self._get_qualified_name(seq_name)

        node = self._add_node(
            node_type="sequence",
            name=seq_name,
            file_path=str(file_path),
            line_start=1,
            line_end=1,
            metadata={"result": str(data)[:200]},
            qualified_name=qualified_name,
        )

        if parent_node:
            self._add_edge(parent_node, node, "contains")

        for i, item in enumerate(data):
            item_name = f"{seq_name}[{i}]"
            qualified_item = self._get_qualified_name(item_name)

            if isinstance(item, (dict, list)):
                item_node = self._add_node(
                    node_type="scalar",
                    name=item_name,
                    file_path=str(file_path),
                    line_start=1,
                    line_end=1,
                    metadata={"result": f"{type(item).__name__}"},
                    qualified_name=qualified_item,
                )
                self._add_edge(node, item_node, "has_item")

                self._extract_nodes(item, file_path, qualified_item, item_node)
            else:
                item_node = self._add_node(
                    node_type="scalar",
                    name=item_name,
                    file_path=str(file_path),
                    line_start=1,
                    line_end=1,
                    metadata={"result": str(item)[:200]},
                    qualified_name=qualified_item,
                )
                self._add_edge(node, item_node, "has_item")

    def _get_qualified_name(self, name: str) -> str:
        """Build qualified name from current context."""
        parts = []
        if self._current_module:
            parts.append(self._current_module.name)
        if name:
            parts.append(name)
        return ".".join(parts)

    def _add_node(
        self,
        node_type: str,
        name: str,
        file_path: str,
        line_start: int,
        line_end: int,
        metadata: dict,
        qualified_name: str,
    ) -> GraphNode:
        """Add a graph node."""
        node_id = str(uuid4())
        node = GraphNode(
            id=node_id,
            type=node_type,
            name=name,
            file_path=file_path,
            line_start=line_start,
            line_end=line_end,
            node_metadata=metadata,
        )
        self._nodes_by_id[node.id] = node
        self.result.nodes.append(node)
        return node

    def _add_edge(self, source: GraphNode, target: GraphNode, edge_type: str) -> None:
        """Add a graph edge."""
        edge_id = str(uuid4())
        edge = GraphEdge(
            id=edge_id,
            source_id=source.id,
            target_id=target.id,
            type=edge_type,
            edge_metadata={},
        )
        self._edges.append(edge)
        self.result.edges.append(edge)
