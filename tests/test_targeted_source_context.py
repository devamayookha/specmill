from pathlib import Path

from specmill.factory_pipeline import _build_source_context


def test_large_module_uses_targeted_source_excerpts(tmp_path):
    repository = tmp_path / "repo"
    package = repository / "src" / "demo"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")

    huge_body = "x" * 40000
    source = (
        "from pathlib import Path\n\n"
        "class Widget:\n"
        "    def __init__(self, enabled=False):\n"
        "        self.enabled = enabled\n\n"
        "    def execute(self):\n"
        "        return self.enabled\n\n"
        "    def unrelated_large_method(self):\n"
        f"        return {huge_body!r}\n"
    )
    (package / "core.py").write_text(source, encoding="utf-8")

    analysis = {
        "package_name": "demo",
        "package_root": str(package),
        "modules": [
            {"path": "demo/core.py", "module": "demo.core"},
        ],
    }
    candidate = {
        "affected_modules": ["demo/core.py"],
        "related_symbols": [
            "demo.core.Widget",
            "demo.core.Widget.execute",
        ],
        "absence_probes": [
            {
                "module": "demo.core",
                "symbol": "Widget",
                "keyword": "enabled_by_default",
            }
        ],
    }

    context, paths = _build_source_context(repository, analysis, candidate)

    excerpt = context["src/demo/core.py"]
    assert paths == ["src/demo/core.py"]
    assert len(source) > 30000
    assert len(excerpt) < 30000
    assert "ORIGINAL SOURCE LINES" in excerpt
    assert "class Widget:" in excerpt
    assert "def __init__(self, enabled=False):" in excerpt
    assert "def execute(self):" in excerpt
    assert "unrelated_large_method" in excerpt  # listed in the API outline only
    assert huge_body not in excerpt
