"""Controles de planes locales. Nunca escribir en la memoria del usuario."""
from unittest import TestCase
from unittest.mock import Mock

from SQGrafo import impact


def response(key):
    item = dict(grupo="origen:tools",estado="pendiente",huella="a"*64,archivos=1,evidencia=None)
    return dict(clave=key,origenes=impact.PLANS[key],profundidad=2,recortado=False,
                grupos=[item],grupos_total=1,archivos_total=1,quedan=0,siguiente=None,
                estados={"pendiente":1},marcas_fuera_del_mapa=0)


class Impact(TestCase):
    def test_create_only_absent(self):
        first,*others = impact.PLANS
        catalog = dict(planes=[dict(clave=first)],total=1,siguiente=None)
        query = Mock(side_effect=[catalog,response(first),*map(response,others)])
        self.assertEqual(list(impact.collect(query,True)),list(impact.PLANS))
        self.assertEqual([c.args[0] for c in query.call_args_list],
                         ["grupos_listar","grupos_estado"]+["grupos_crear"]*len(others))
        self.assertEqual(query.call_args.kwargs["clave"],others[-1])

    def test_no_automatic_marks(self):
        query = Mock(return_value=dict(planes=[],total=0,siguiente=None))
        self.assertEqual(impact.collect(query),{})
        query.assert_called_once_with("grupos_listar",limite=100)

    def test_incomplete(self):
        key = next(iter(impact.PLANS))
        for change in (dict(recortado=True),dict(quedan=1),dict(origenes=["otro"]),
                       dict(estados={"verificado":1}),dict(archivos_total=2)):
            with self.subTest(change=change),self.assertRaises(ValueError):
                impact.validate(dict(response(key),**change),key)

    def test_mark(self):
        key = next(iter(impact.PLANS))
        plan = response(key)
        plan["estados"] = {"verificado":1}
        group = plan["grupos"][0]
        group["estado"] = "verificado"
        with self.assertRaises(ValueError):
            impact.validate(plan,key)
        group.update(evidencia="prueba local",huella="antigua")
        with self.assertRaises(ValueError):
            impact.validate(plan,key)
        group.update(huella="b"*64,estado="desactualizado")
        plan["estados"] = {"desactualizado":1}
        self.assertEqual(impact.validate(plan,key)["estados"],{"desactualizado":1})
