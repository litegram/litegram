from pathlib import Path

from scripts.api_tool.gen import Generator
from scripts.api_tool.model import Schema
from scripts.api_tool.parse import write_schema
from scripts.api_tool.patch import patch_object_file


def test_new_references_and_return_types(tmp_path):
    schema = Schema.load(Path(__file__).resolve().parents[1] / ".api/schema.json")
    generator = Generator(schema)
    method = schema.object("getMe")
    assert method and method.is_method
    assert "__returning__ = BotFullInfo" in generator.render_method_file(method)
    obj = schema.object("WriteAccessAllowed")
    assert obj and not obj.is_method
    path = tmp_path / "write_access_allowed.py"
    path.write_text(
        "from __future__ import annotations\n\nfrom .base import TelegramObject\n\n"
        'class WriteAccessAllowed(TelegramObject):\n    """\n    Old version.\n    """\n'
    )
    result = patch_object_file(path, obj, generator, generator.render_type_file(obj))
    assert "from .user import User" in result
    assert "from typing import TYPE_CHECKING" in result
    compile(result, str(path), "exec")


def test_entity_cache_paths(tmp_path):
    write_schema(
        {
            "items": [
                {
                    "title": "Test",
                    "anchor": "test",
                    "children": [{"name": "User", "category": "types"}, {"name": "getMe", "category": "methods"}],
                }
            ]
        },
        tmp_path,
    )
    assert (tmp_path / "types" / "User" / "entity.json").is_file()
    assert (tmp_path / "methods" / "getMe" / "entity.json").is_file()
