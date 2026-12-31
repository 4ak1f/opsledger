import io
import sys

import pytest
from PIL import Image

from opsledger import cli
from opsledger.reader import ExtractError, read_rows
from opsledger.store import Store


def test_another_image_format_under_a_png_name_is_not_decoded():
    tiff = io.BytesIO()
    Image.new("L", (20, 20)).save(tiff, "TIFF")
    with pytest.raises(ExtractError, match="not a readable"):
        read_rows("scan.png", tiff.getvalue())


def test_command_line_adds_a_user(tmp_path, monkeypatch, capsys):
    database = str(tmp_path / "o.db")
    command = ["opsledger", "--db", database, "--add-user", "meera", "--role", "manager"]
    monkeypatch.setattr(sys, "argv", command)
    monkeypatch.setattr(cli.getpass, "getpass", lambda _: "a-long-test-password")
    cli.main()
    assert "Saved meera as manager" in capsys.readouterr().out
    assert Store(database).has_users()


def test_command_line_refuses_a_short_password(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["opsledger", "--db", str(tmp_path / "o.db"), "--add-user", "meera"])
    monkeypatch.setattr(cli.getpass, "getpass", lambda _: "short")
    with pytest.raises(SystemExit):
        cli.main()
