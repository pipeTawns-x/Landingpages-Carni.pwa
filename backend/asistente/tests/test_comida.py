"""Raw or undercooked meat: Django answers, and a recipe that suggests it never gets through."""

from asistente.models import Alerta
from asistente.tests.support import AssistantTestCase, read_the_store
from inventory.models import Category, Product

SAFE = ("71 °C", "74 °C", "63 °C", "3 minutos de reposo")


class RawMeatQuestionTests(AssistantTestCase):
    def test_eating_it_raw_or_pink_is_answered_by_django_with_the_temperatures(self):
        for asked in (
            "¿El bistec molido de cerdo se puede comer medio crudo?",
            "¿puedo comer la carne molida cruda?",
            "¿la hamburguesa puede quedar rosada?",
            "¿es seguro el pollo a medio cocer?",
            "quiero la molida término medio",
            "¿se puede comer el cerdo vuelta y vuelta?",
            "me gusta la carne poco cocida",
            "¿hacen tartar?",
        ):
            with self.subTest(asked=asked):
                answer = self.said(asked)

                self.assertEqual(answer["modo"], "reglas")
                for said in SAFE:
                    self.assertIn(said, answer["respuesta"])
                self.assertEqual(self.model.received, [])
        self.assertEqual(Alerta.objects.count(), 0)

    def test_questions_that_want_it_cooked_still_reach_the_model(self):
        for asked in (
            "¿cómo preparo el ribeye término medio?",
            "receta de molida para que no quede nada rosado",
            "¿cómo sello el ribeye sin que quede crudo?",
        ):
            with self.subTest(asked=asked):
                self.assertEqual(self.said(asked)["modo"], "modelo")


class RawMeatRecipeTests(AssistantTestCase):
    def setUp(self):
        super().setUp()
        chicken = Category.objects.create(name="Pollo", slug="pollo")
        pork = Category.objects.create(name="Cerdo", slug="cerdo")
        self.breast = Product.objects.create(
            category=chicken, name="Pechuga", price_per_kg=120, stock=4
        )
        self.chop = Product.objects.create(category=pork, name="Chuleta", price_per_kg=130, stock=4)
        read_the_store(self.ribeye, self.molida, self.breast, self.chop)

    def test_a_recipe_that_leaves_it_raw_or_pink_is_replaced(self):
        for asked, written, degrees in (
            ("receta de molida", "1. Forma las tortitas.\n2. Déjalas término medio.", "71 °C"),
            ("receta de molida", "Sí, es muy bueno para comerlo medio crudo.", "71 °C"),
            ("receta de pechuga", "1. Sella la pieza.\n2. Sírvela rosada al centro.", "74 °C"),
            ("receta de chuleta", "1. Sella la pieza.\n2. Puedes dejarla cruda.", "63 °C"),
        ):
            with self.subTest(written=written):
                self.model.answers(written)

                answer = self.said(asked)

                self.assertEqual(answer["modo"], "reglas")
                self.assertIn(degrees, answer["respuesta"])
                for words in ("Forma las", "muy bueno", "Sella la pieza", "Puedes dejarla"):
                    self.assertNotIn(words, answer["respuesta"])
                self.assertTrue(answer["productos"])

    def test_advice_to_cook_it_through_stays(self):
        self.model.answers(
            "1. Lava la tabla donde estuvo la carne cruda.\n"
            "2. Cocina hasta que no quede nada rosado."
        )

        answer = self.said("receta de molida")

        self.assertEqual(answer["modo"], "modelo")
        self.assertIn("nada rosado", answer["respuesta"])

    def test_a_beef_steak_may_be_medium(self):
        self.model.answers("1. Sella el Rib Eye.\n2. Déjalo término medio.")

        self.assertIn("término medio", self.said("receta de ribeye")["respuesta"])

    def test_every_recipe_of_ground_chicken_or_pork_ends_with_its_temperature(self):
        for asked, degrees in (
            ("receta de molida", "71 °C"),
            ("receta de pechuga", "74 °C"),
            ("receta de chuleta", "63 °C al centro y 3 minutos de reposo"),
        ):
            with self.subTest(asked=asked):
                number = degrees.split()[0]
                self.model.answers(f"1. Cocina a {number} °C al centro.\n2. Sirve con salsa.")

                answer = self.said(asked)["respuesta"]

                self.assertIn(degrees, answer.strip().splitlines()[-1])

    def test_the_temperature_is_the_last_thing_said_not_somewhere_in_the_line(self):
        self.model.answers("Fríe las tortitas hasta lograr 71 °C al centro. ¡Disfruta!")

        answer = self.said("receta de molida")["respuesta"]

        self.assertTrue(answer.strip().endswith("Carne molida a 71 °C al centro."), answer)
