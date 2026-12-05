import sys, zipfile, pathlib, shutil

wheels = pathlib.Path(sys.argv[1])
dest = pathlib.Path(sys.argv[2])
dest.mkdir(parents=True, exist_ok=True)
for w in sorted(wheels.glob("*.whl")):
    with zipfile.ZipFile(w) as z:
        z.extractall(dest)
    print("extracted", w.name)
print("done ->", dest)
