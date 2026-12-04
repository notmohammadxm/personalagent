from personal_agent.db import Database
from personal_agent.integrations import organize_preview, organize_folder


def test_task_deduplication_and_priority_order(tmp_path):
    db = Database(tmp_path / "test.sqlite3")
    first, created = db.add_task("Study physics", priority="high", source="school")
    assert created is True
    again, created_again = db.add_task("Study physics", priority="urgent", source="manual")
    assert created_again is False
    assert again["id"] == first["id"]
    db.add_task("Buy notebook", priority="low")
    assert db.list_tasks()[0]["title"] == "Study physics"


def test_task_status_update(tmp_path):
    db = Database(tmp_path / "test.sqlite3")
    task, _ = db.add_task("Finish homework")
    db.update_task(task["id"], status="done")
    assert db.list_tasks("done")[0]["title"] == "Finish homework"


def test_safe_folder_organization_preview(tmp_path):
    folder = tmp_path / "inbox"
    folder.mkdir()
    (folder / "scan.pdf").write_text("pdf")
    (folder / "photo.jpg").write_text("image")
    preview = organize_preview(str(folder))
    assert len(preview["Documents"]) == 1
    assert len(preview["Images"]) == 1
    assert (folder / "scan.pdf").exists()
    moved = organize_folder(str(folder), preview)
    assert moved == 2
    assert (folder / "Documents" / "scan.pdf").exists()
    assert (folder / "Images" / "photo.jpg").exists()
