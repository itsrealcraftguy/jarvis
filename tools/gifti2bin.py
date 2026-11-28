"""fsaverage5 (FreeSurfer, aus dem nilearn-Wheel) -> brain.bin fuer die 3D-Seite: je Haelfte nv,nf,Positionen,Dreiecke,sulc,curv."""
import zipfile, glob, gzip, base64, zlib, struct, xml.etree.ElementTree as ET
import numpy as np
z = zipfile.ZipFile(glob.glob("/tmp/nl/nilearn-*.whl")[0]); B = "nilearn/datasets/data/fsaverage5/"
def arrays(name):
    root = ET.fromstring(gzip.decompress(z.read(B + name)))
    out = []
    for da in root.iter("DataArray"):
        raw = base64.b64decode(da.find("Data").text.strip()); enc = da.get("Encoding")
        if "GZip" in enc: raw = zlib.decompress(raw)
        dt = {"NIFTI_TYPE_FLOAT32": "<f4", "NIFTI_TYPE_INT32": "<i4", "NIFTI_TYPE_UINT8": "u1"}[da.get("DataType")]
        if da.get("Endian", "LittleEndian") == "BigEndian": dt = dt.replace("<", ">")
        a = np.frombuffer(raw, dtype=dt); dims = [int(da.get(f"Dim{i}")) for i in range(int(da.get("Dimensionality")))]
        out.append((da.get("Intent"), a.reshape(dims)))
    return out
buf = b""
for h in ("left", "right"):
    pial = arrays(f"pial_{h}.gii.gz"); pos = next(a for i, a in pial if "POINTSET" in i).astype("<f4"); tri = next(a for i, a in pial if "TRIANGLE" in i).astype("<u4")
    sulc = arrays(f"sulc_{h}.gii.gz")[0][1].astype("<f4").ravel(); curv = arrays(f"curv_{h}.gii.gz")[0][1].astype("<f4").ravel()
    print(h, pos.shape, tri.shape, "sulc", round(float(sulc.min()), 2), round(float(sulc.max()), 2), "curv", round(float(curv.min()), 2), round(float(curv.max()), 2), "bbox", pos.min(0).round(1), pos.max(0).round(1))
    buf += struct.pack("<II", len(pos), len(tri)) + pos.tobytes() + tri.tobytes() + sulc.tobytes() + curv.tobytes()
open("/opt/jarvis/jarvis/hud/lib/brain.bin", "wb").write(buf); print("brain.bin", len(buf), "Bytes")
