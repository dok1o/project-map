import sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from projmap import ask, names, scanner, search

FILES = """02-n8n/scripts/export.ps1|# Найдите файлы и папки, которые нужны. Нужна папка? Нужны файлы
04-whatsapp-booking/README.md|# Запись клиентов
04-whatsapp-booking/app/main.py|def start(): pass
05-monitor-bot/README.md|# Бот следит за сайтами
Договоры/Договор аренды офиса 2026.docx|
Договоры/Архив/Договор аренды офиса 2024.docx|
Договоры/Договор поставки Ромашка.docx|
Финансы/Бюджет 2026.xlsx|
Финансы/Зарплата март.xlsx|
Финансы/Зарплата апрель.xlsx|
Финансы/budget_Q3_final.xlsx|
Клиенты/Kaspi/Коммерческое предложение.docx|
Презентации/Pitch deck Kaspi.pptx|
Презентации/Otchet_po_prodazham.pptx|
Презентации/Фотосинтез.pptx|
Личное/Паспорт скан.jpg|
Кадры/Резюме Смирнова.docx|
Кадры/График отпусков.xlsx|"""


class Search(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        for line in FILES.splitlines():
            path, _, text = line.partition("|")
            f = Path(cls.tmp.name) / path
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text, encoding="utf8")
        cls.ix = scanner.scan(cls.tmp.name)

    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()

    def find(self, text): return search.run([("p", self.ix)], text, names={"p": "Портфолио"})["parts"]

    def test_first_answer(self):
        for text, want in {
            "Найди мне в портфолии файл с ватспапп": "04-whatsapp-booking", "не то мне нужна папка whatsapp": "04-whatsapp-booking", "вотсап": "04-whatsapp-booking",
            "дагавор арэнды": "Договоры/Договор аренды офиса 2026.docx", "договор аренды 2024": "Договоры/Архив/Договор аренды офиса 2024.docx", "ljujdjh gjcnfdrb": "Договоры/Договор поставки Ромашка.docx",
            "бюджет q3": "Финансы/budget_Q3_final.xlsx", "таблица с зарплатой за апрель": "Финансы/Зарплата апрель.xlsx", "презентация для каспи": "Презентации/Pitch deck Kaspi.pptx", "кп каспи": "Клиенты/Kaspi/Коммерческое предложение.docx",
            "отчёт по продажам": "Презентации/Otchet_po_prodazham.pptx", "презентация про фотосинтез": "Презентации/Фотосинтез.pptx", "скан паспорта": "Личное/Паспорт скан.jpg",
        }.items():
            with self.subTest(text): self.assertEqual(self.find(text)[0]["files"][0]["path"], want)

    def test_several_requests_in_one_line(self):
        for text, want in {
            "найди мне документ ворд договор поставки, потом найди мне эксель с зарплатой за март": ["Договор поставки Ромашка.docx", "Зарплата март.xlsx"],
            "резюме смирновой, график отпусков и питч для каспи": ["Резюме Смирнова.docx", "График отпусков.xlsx", "Pitch deck Kaspi.pptx"],
            "договор аренды, офис": ["Договор аренды офиса 2026.docx"], "файл, где записаны клиенты": ["README.md"],
        }.items():
            with self.subTest(text): self.assertEqual([p["files"][0]["path"].split("/")[-1] for p in self.find(text)], want)

    def test_says_when_unsure(self):
        self.assertTrue(self.find("договор поставки")[0]["sure"]); self.assertFalse(self.find("договор с марсианами")[0]["sure"])
        self.assertEqual(self.find("эксель паспорт")[0]["missing"], "Excel"); self.assertEqual(self.find("абракадабра")[0]["files"], [])
        self.assertEqual(self.find("все презентации")[0]["total"], 3); self.assertEqual(self.find(""), []); self.assertEqual(self.find("найди"), [])

    def test_asked_type_is_not_there(self):
        """Other files do not stand in for a type that was asked for, unless they are named like it."""
        video, pdf, other = (self.find(x)[0] for x in ("видео про сайты", "пдф про сайты", "пдф договор аренды офиса 2026"))
        self.assertEqual((video["files"], video["missing"], video["none"]), ([], "видео", True))
        self.assertEqual((pdf["files"], pdf["missing"]), ([], "PDF"))
        self.assertEqual((other["files"][0]["path"], other["missing"]), ("Договоры/Договор аренды офиса 2026.docx", "PDF"))

    def test_whole_file_names(self):
        one, two = self.find("Фотосинтез.pptx, Бюджет.xlsx и что-то")[:2]
        self.assertEqual((one["ask"], one["files"][0]["path"]), ("Фотосинтез.pptx", "Презентации/Фотосинтез.pptx"))
        self.assertEqual(two["files"][0]["path"], "Финансы/Бюджет 2026.xlsx")

    def test_chosen_project_comes_first(self):
        with tempfile.TemporaryDirectory() as d:
            for n in ("Договор аренды склада.docx", "Отпуск.txt"): (Path(d) / n).write_text("", encoding="utf8")
            both = [("p", self.ix), ("q", scanner.scan(d))]
            find = lambda text, here="q": search.run(both, text, names={"p": "Портфолио", "q": "Склад"}, here=here)["parts"][0]
            r = find("договор аренды"); self.assertEqual(({f["id"] for f in r["files"]}, r["more"]), ({"q"}, []))
            r = find("договор аренды", "p"); self.assertEqual(({f["id"] for f in r["files"]}, r["more"]), ({"p"}, []))
            r = find("презентация про фотосинтез"); self.assertEqual((r["files"], r["more"][0]["path"], r["more"][0]["id"]), ([], "Презентации/Фотосинтез.pptx", "p"))
            r = find("найди в портфолии договор аренды"); self.assertEqual((r["files"][0]["id"], r["more"][0]["id"]), ("q", "p"))  # a project named in the request is shown below, never put first
            r = find("видео про сайты"); self.assertEqual((r["files"], r["more"], r["none"]), ([], [], True))

    def test_sounds(self):
        for a, b in (("whatsapp", "вацап"), ("roblox", "роблокс"), ("budget", "бюджет"), ("kaspi", "каспи")):
            with self.subTest(a): self.assertGreater(names.alike(names.sound(b), names.sound(a)), 0.9)
        self.assertLess(names.alike(names.sound("март"), names.sound("май")), 0.5)

    def test_kinds(self):
        self.assertEqual(ask.types(ask.understand("документ ворд про налоги").kinds) & {".docx", ".xlsx"}, {".docx"})
        self.assertEqual(ask.understand("путь к папке данных").kinds, [])


if __name__ == "__main__": unittest.main()
