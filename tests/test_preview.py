"""How documents are drawn: small files made by hand, only with the parts that matter."""
import base64
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import worker
from projmap import preview

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
S = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
P = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"'
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")


def links(*items):
    return "<Relationships>" + "".join(f'<Relationship Id="{i}" Type="x/{kind}" Target="{to}"/>' for i, kind, to in items) + "</Relationships>"


def box(x, y, w, h):
    return f'<a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm>'


def words(data) -> str:
    """All texts of a drawn document, in order."""
    if isinstance(data, dict):
        return " ".join(words(v) for v in data.values())
    if isinstance(data, list):
        return " ".join(map(words, data))
    return data if isinstance(data, str) else ""


class Previews(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)

    def make(self, name: str, parts: dict) -> Path:
        path = Path(self.dir.name) / name
        with zipfile.ZipFile(path, "w") as z:
            for part, data in parts.items():
                z.writestr(part, data)
        return path

    def test_word(self):
        path = self.make("a.docx", {"word/document.xml": f"""<w:document {W}><w:body>
          <w:p><w:r><w:rPr><w:b/><w:color w:val="C00000"/></w:rPr><w:t>Договор</w:t></w:r><w:r><w:t xml:space="preserve"> аренды</w:t></w:r></w:p>
          <w:tbl><w:tr><w:tc><w:p><w:r><w:t>Месяц</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>Сумма</w:t></w:r></w:p></w:tc></w:tr></w:tbl>
        </w:body></w:document>"""})
        d = preview.build(path)
        self.assertEqual(d["kind"], "word")
        first, look = d["blocks"][0]["r"][0]
        self.assertEqual((first, look["b"], look["c"].lower()), ("Договор", 1, "#c00000"))
        self.assertEqual([b["k"] for b in d["blocks"][:2]], ["p", "table"])
        self.assertIn("Сумма", words(d["blocks"][1]))

    def test_excel(self):
        path = self.make("a.xlsx", {
            "_rels/.rels": links(("r1", "officeDocument", "xl/workbook.xml")),
            "xl/workbook.xml": f'<workbook {S} xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Бюджет" sheetId="1" r:id="r1"/></sheets></workbook>',
            "xl/_rels/workbook.xml.rels": links(("r1", "worksheet", "worksheets/sheet1.xml")),
            "xl/styles.xml": f'<styleSheet {S}><numFmts><numFmt numFmtId="170" formatCode="dd.mm.yyyy"/></numFmts><cellXfs><xf numFmtId="0"/><xf numFmtId="170"/><xf numFmtId="10"/></cellXfs></styleSheet>',
            "xl/worksheets/sheet1.xml": f'<worksheet {S}><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Аренда</t></is></c><c r="B1" s="1"><v>46027</v></c><c r="C1" s="2"><v>0.25</v></c></row></sheetData></worksheet>',
        })
        sheet = preview.build(path)["sheets"][0]
        self.assertEqual(sheet["name"], "Бюджет")
        self.assertEqual([c[0] if isinstance(c, list) else c for c in sheet["rows"][0]], ["Аренда", "05.01.2026", "25,00%"])

    def test_slides(self):
        chart = f"""<c:chartSpace {P}><c:chart><c:plotArea><c:barChart><c:barDir val="col"/><c:ser><c:tx><c:strRef><c:strCache><c:pt idx="0"><c:v>Заявки</c:v></c:pt></c:strCache></c:strRef></c:tx>
          <c:cat><c:strRef><c:strCache><c:ptCount val="2"/><c:pt idx="0"><c:v>Май</c:v></c:pt><c:pt idx="1"><c:v>Июнь</c:v></c:pt></c:strCache></c:strRef></c:cat>
          <c:val><c:numRef><c:numCache><c:ptCount val="2"/><c:pt idx="0"><c:v>10</c:v></c:pt><c:pt idx="1"><c:v>25</c:v></c:pt></c:numCache></c:numRef></c:val></c:ser></c:barChart></c:plotArea></c:chart></c:chartSpace>"""
        path = self.make("a.pptx", {
            "_rels/.rels": links(("r1", "officeDocument", "ppt/presentation.xml")),
            "ppt/presentation.xml": f'<p:presentation {P}><p:sldIdLst><p:sldId id="256" r:id="r1"/></p:sldIdLst><p:sldSz cx="1000" cy="500"/></p:presentation>',
            "ppt/_rels/presentation.xml.rels": links(("r1", "slide", "slides/slide1.xml")),
            "ppt/slides/_rels/slide1.xml.rels": links(("r1", "chart", "../charts/chart1.xml"), ("r2", "image", "../media/a.png")),
            "ppt/slides/slide1.xml": f"""<p:sld {P}><p:cSld><p:spTree>
              <p:sp><p:nvSpPr><p:nvPr/></p:nvSpPr><p:spPr>{box(100, 50, 500, 100)}<a:solidFill><a:srgbClr val="FF0000"/></a:solidFill></p:spPr><p:txBody><a:bodyPr/><a:p><a:r><a:t>Стратегия</a:t></a:r></a:p></p:txBody></p:sp>
              <p:pic><p:nvPicPr><p:nvPr/></p:nvPicPr><p:blipFill><a:blip r:embed="r2"/></p:blipFill><p:spPr>{box(0, 0, 100, 100)}</p:spPr></p:pic>
              <p:graphicFrame>{box(0, 250, 500, 250).replace("a:xfrm", "p:xfrm")}<a:graphic><a:graphicData><c:chart r:id="r1"/></a:graphicData></a:graphic></p:graphicFrame>
            </p:spTree></p:cSld></p:sld>""",
            "ppt/charts/chart1.xml": chart, "ppt/media/a.png": PNG,
        })
        d = preview.build(path)
        self.assertEqual((d["kind"], d["total"]), ("slides", 1))
        title, pic, graph = d["slides"][0]["s"]
        self.assertEqual((title["x"], title["y"], title["w"], title["h"]), (10, 10, 50, 20))
        self.assertIn("Стратегия", words(title))
        self.assertIn("Июнь", words(graph["chart"]))
        self.assertEqual(preview.picture(path, pic["pic"]), ("png", PNG))

    def test_only_pictures_leave_a_document(self):
        path = self.make("a.docx", {"word/document.xml": "<a/>", "word/media/a.png": PNG})
        for part in ("word/document.xml", "word/media/b.png", "../a.png"):
            with self.assertRaises(ValueError):
                preview.picture(path, part)

    def test_broken_and_dangerous_files(self):
        folder = Path(self.dir.name)
        (folder / "broken.docx").write_bytes(b"PK not a zip")
        self.make("bomb.docx", {"word/document.xml": '<!DOCTYPE a [<!ENTITY x "xx">]><a>&x;</a>'})
        (folder / "fake.pdf").write_bytes(b"<script>alert(1)</script>")
        (folder / "real.pdf").write_bytes(b"%PDF-1.4 ...")
        (folder / "old.doc").write_bytes(b"not an office file")
        project = dict(id="a", name="a", path=str(folder), exclude=[])
        view = lambda name: worker.handle("view", dict(project=project, path=name))
        for name in ("broken.docx", "bomb.docx", "old.doc"):
            self.assertNotIn("paper", view(name), name)
        self.assertTrue(view("real.pdf")["pdf"])
        self.assertEqual(worker.handle("bytes", dict(project=project, path="real.pdf", part=""))["type"], "application/pdf")
        for name in ("fake.pdf", "broken.docx", "../secret.pdf"):
            with self.assertRaises(ValueError):
                worker.handle("bytes", dict(project=project, path=name, part=""))


if __name__ == "__main__":
    unittest.main()
