import unittest

import cache_memoria as cm


class TestCacheMemoria(unittest.TestCase):
    def test_despeja_vencidos(self):
        dados = {
            "a": {"quando": 0.0, "valor": 1},
            "b": {"quando": 900.0, "valor": 2},
            "c": {"valor": 3},
        }
        removidas = cm.despejar_vencidos(dados, agora=1000.0, ttl_seg=300)
        self.assertEqual(removidas, 2)  # a venceu; c sem carimbo conta vencida
        self.assertEqual(list(dados), ["b"])

    def test_limitar_remove_mais_antigas(self):
        dados = {str(i): i for i in range(10)}
        self.assertEqual(cm.limitar_entradas(dados, 4), 6)
        self.assertEqual(list(dados), ["6", "7", "8", "9"])

    def test_registrar_atualiza_como_mais_recente(self):
        dados = {"a": 1, "b": 2, "c": 3}
        cm.registrar_limitado(dados, "a", 10, maximo=3)
        self.assertEqual(list(dados), ["b", "c", "a"])
        cm.registrar_limitado(dados, "d", 4, maximo=3)
        self.assertEqual(list(dados), ["c", "a", "d"])

    def test_registrar_despeja_vencidos_antes_do_teto(self):
        dados = {
            "velho": {"quando": 0.0},
            "novo": {"quando": 950.0},
        }
        cm.registrar_limitado(
            dados, "outro", {"quando": 1000.0}, maximo=2,
            agora=1000.0, ttl_seg=300,
        )
        self.assertEqual(list(dados), ["novo", "outro"])

    def test_tocar(self):
        dados = {"a": 1, "b": 2}
        cm.tocar(dados, "a")
        self.assertEqual(list(dados), ["b", "a"])
        cm.tocar(dados, "inexistente")
        self.assertEqual(list(dados), ["b", "a"])

    def test_entradas_invalidas_nao_quebram(self):
        self.assertEqual(cm.despejar_vencidos(None, 0, 10), 0)
        self.assertEqual(cm.limitar_entradas(None, 2), 0)
        cm.registrar_limitado(None, "a", 1, 2)


if __name__ == "__main__":
    unittest.main()
