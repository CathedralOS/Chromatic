"""Check relative imports in test modules without importing their dependencies."""
import ast
from functools import cache
import symtable

from .packages import require_file


def check_imports(root):
    @cache
    def exports(package):
        # "from . import name" can name a package binding or a sibling
        # module. Count explicit definitions and re-exports, even when
        # the package initializer cannot run on this host.
        init = package / "__init__.py"
        if not init.is_file():
            return set()
        require_file(root, init.relative_to(root).as_posix(), "package initializer")
        table = symtable.symtable(init.read_bytes(), str(init), "exec")
        return {s.get_name() for s in table.get_symbols() if s.is_assigned() or s.is_imported()}

    def require_module(path, owner):
        if path.is_dir() and path.resolve().is_relative_to(root.resolve()):
            return  # Regular or namespace package.
        require_file(root, path.with_suffix(".py").relative_to(root).as_posix(), owner)

    for path in sorted(root.rglob("*.py")):
        relative = path.relative_to(root)
        require_file(root, relative.as_posix(), "Python test")
        try:
            tree = ast.parse(path.read_bytes(), filename=str(relative))
            for node in ast.walk(tree):
                if not isinstance(node, ast.ImportFrom) or not node.level:
                    continue
                owner = f"{relative}:{node.lineno}"
                if node.level > len(relative.parts):
                    raise ValueError(f"{owner} relative import leaves {root.name}")
                package = path.parents[node.level - 1]
                if node.module:
                    require_module(package.joinpath(*node.module.split(".")), owner)
                else:
                    for alias in node.names:
                        if alias.name != "*" and alias.name not in exports(package):
                            require_module(package / alias.name, owner)
        except SyntaxError as error:
            raise ValueError(f"{error.filename}:{error.lineno} {error.msg}") from error
