import pathlib
import secrets
import shutil

root = pathlib.Path(__file__).resolve().parent.parent
env = root / ".env"
if not env.exists():
    env.write_text(
        "DJANGO_SECRET_KEY="
        + secrets.token_urlsafe(64)
        + "\nDJANGO_DEBUG=true\nDJANGO_ALLOWED_HOSTS=localhost,127.0.0.1\n",
        encoding="utf-8",
    )
for name in ("teacher_photos", "employee_images"):
    source = root / name
    target = root / "media" / name
    if source.exists():
        for item in source.rglob("*"):
            if item.is_file():
                destination = target / item.relative_to(source)
                destination.parent.mkdir(parents=True, exist_ok=True)
                if not destination.exists():
                    shutil.copy2(item, destination)
print("Local environment prepared; existing files preserved.")
