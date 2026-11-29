import zipfile

# Alle GTFS-komponenten, die im ZIP enthalten sein sollen
GTFS_FILES = [
    "agency.txt",
    "stops.txt",
    "routes.txt",
    "trips.txt",
    "stop_times.txt",
    "calendar_dates.txt",
    "shapes.txt",
    "feed_info.txt"
]

ZIP_NAME = "optima_gtfs.zip"

def build_zip(output=ZIP_NAME):
    print(f"📦 Erzeuge {output} ...")

    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as zipf:
        for fname in GTFS_FILES:
            zipf.write(fname)
            print(f"  ➕ {fname}")

    print(f"✅ ZIP-Datei erstellt: {output}")

if __name__ == "__main__":
    build_zip()
