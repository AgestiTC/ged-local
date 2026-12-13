"""Une fausse reMarkable : de vraies pages `.rm` (v5 et v6) et l'arborescence `xochitl`, en mémoire."""
import io
import json
import struct
import tarfile
import uuid
from pathlib import Path

from services.remarkable.tablette import TabletteEnVeille, deballer_note

CARNET = "11111111-1111-4111-8111-111111111111"
VIEUX = "22222222-2222-4222-8222-222222222222"
LIVRE = "33333333-3333-4333-8333-333333333333"
DOSSIER = "44444444-4444-4444-8444-444444444444"


def page_v5(traits: list[list[tuple[float, float]]], outil: int = 4) -> bytes:
    b = b"reMarkable .lines file, version=5          " + struct.pack("<ii", 1, len(traits))
    for pts in traits:
        b += struct.pack("<iiiffi", outil, 0, 0, 2.0, 0.0, len(pts))
        for x, y in pts:
            b += struct.pack("<6f", x, y, 0, 0, 2.5, 0.5)
    return b


def page_v6(texte: str = "", traits: list[list[tuple[float, float]]] | None = None) -> bytes:
    from rmscene import CrdtId, scene_items as si, scene_stream as s
    from rmscene.crdt_sequence import CrdtSequenceItem
    blocs = [b for b in s.simple_text_document(texte or " ") if texte or not isinstance(b, s.RootTextBlock)]
    for i, pts in enumerate(traits or []):
        ligne = si.Line(color=si.PenColor.BLACK, tool=si.Pen.FINELINER_2, thickness_scale=2.0, starting_length=0.0,
                        points=[si.Point(x - 702, y, 0, 0, 10, 128) for x, y in pts])
        blocs.append(s.SceneLineItemBlock(parent_id=CrdtId(0, 11), item=CrdtSequenceItem(
            CrdtId(1, 100 + i), CrdtId(0, 0) if not i else CrdtId(1, 99 + i), CrdtId(0, 0), 0, ligne)))
    sortie = io.BytesIO()
    s.write_blocks(sortie, blocs)
    return sortie.getvalue()


def zigzag(y: float = 300) -> list[tuple[float, float]]:
    return [(200 + 10 * i, y + (20 if i % 2 else 0)) for i in range(60)]


class FausseTablette:
    """Même contrat que `TabletteSSH` ; `fichiers` = {chemin relatif: octets}."""

    def __init__(self):
        self.fichiers: dict[str, bytes] = {}
        self.copies: list[str] = []
        self.endormie_apres: int | None = None

    def dossier(self, uid: str, nom: str, parent: str = "") -> None:
        self.fichiers[f"{uid}.metadata"] = json.dumps({"type": "CollectionType", "visibleName": nom, "parent": parent}).encode()
        self.fichiers[f"{uid}.content"] = b"{}"

    def note(self, uid: str, nom: str, pages: list[bytes], *, parent: str = "", modifie: int = 1_760_000_000_000,
             genre: str = "notebook", pdf: bytes | None = None) -> None:
        ids = [str(uuid.uuid5(uuid.UUID(uid), str(i))) for i in range(len(pages))]
        self.fichiers[f"{uid}.metadata"] = json.dumps({"type": "DocumentType", "visibleName": nom, "parent": parent,
                                                       "lastModified": str(modifie), "deleted": False}).encode()
        self.fichiers[f"{uid}.content"] = json.dumps({"fileType": genre, "cPages": {"pages": [
            {"id": p, **({"redir": {"value": i}} if pdf else {})} for i, p in enumerate(ids)]}}).encode()
        for p, brut in zip(ids, pages):
            self.fichiers[f"{uid}/{p}.rm"] = brut
        if pdf:
            self.fichiers[f"{uid}.pdf"] = pdf

    def archive(self, uid: str) -> io.BytesIO:
        tampon = io.BytesIO()
        with tarfile.open(fileobj=tampon, mode="w") as tar:
            for nom, brut in self.fichiers.items():
                if nom.startswith(uid + "/") or nom == f"{uid}.pdf":
                    info = tarfile.TarInfo(nom)
                    info.size = len(brut)
                    tar.addfile(info, io.BytesIO(brut))
        tampon.seek(0)
        return tampon

    async def catalogue(self) -> dict[str, bytes]:
        return {n: b for n, b in self.fichiers.items() if n.endswith((".metadata", ".content"))}

    async def copier(self, uid: str, dossier: Path) -> None:
        if self.endormie_apres is not None and len(self.copies) >= self.endormie_apres:
            raise TabletteEnVeille("endormie")
        deballer_note(self.archive(uid), uid, dossier)
        self.copies.append(uid)
