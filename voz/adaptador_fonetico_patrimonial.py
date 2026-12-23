"""Adaptador ortográfico y fonético experimental para tlahtolmekauan.

Las reglas de x, ll, tz y acento grave proceden de los acuerdos del usuario.
Las demás correspondencias indicadas como provisionales requieren validación.
No altera archivos ni produce audio. Python 3.10 o posterior.
"""
import argparse
from dataclasses import dataclass
import json
import re
import unicodedata
import unittest

DIGRAFOS = ("ch", "ll", "tl", "tz")
# Secuencias leídas en una sílaba según los ejemplos del usuario.
SECUENCIAS_VOCALICAS = ("ua", "ia")
VOCALES = frozenset("aeio")
LETRAS = frozenset("aehikl mnoptuxyz".replace(" ", ""))
CONFIRMADAS = {"x": "ʃ", "ll": "lː", "tz": "t͡s"}
SIMPLES = {c: c for c in "aeioklm npt".replace(" ", "")}
PROVISIONALES = {"ch": "t͡ʃ", "tl": "t͡ɬ", "h": "h", "z": "s"}
MAPA = {**SIMPLES, **PROVISIONALES, **CONFIRMADAS, "ua": "wa", "ia": "ia̯"}


@dataclass(frozen=True)
class Unidad:
	grafia: str
	inicio: int
	fin: int


def unidades(palabra):
	"""Reconoce dígrafos sin cambiar las posiciones en la escritura."""
	resultado = []
	i = 0
	while i < len(palabra):
		par = palabra[i:i + 2]
		g = par if par in DIGRAFOS or par in SECUENCIAS_VOCALICAS else palabra[i]
		resultado.append(Unidad(g, i, i + len(g)))
		i += len(g)
	return resultado


def silabificar(palabra, partes):
	"""Propone límites para casos simples. Devuelve sílabas, límites y avisos."""
	avisos = []
	if any(u.grafia in {"u", "y"} for u in partes):
		return None, None, ["u o y: falta determinar su función silábica en esta palabra."]
	nucleos = [i for i, u in enumerate(partes) if u.grafia in VOCALES or u.grafia in SECUENCIAS_VOCALICAS]
	if not nucleos:
		return None, None, ["No se identificó un núcleo vocálico."]
	cortes = []
	for anterior, siguiente in zip(nucleos, nucleos[1:]):
		entre = partes[anterior + 1:siguiente]
		if not entre:
			return None, None, ["Vocales contiguas: falta validar hiato o diptongo."]
		ultima = entre[-1]
		if len(entre) > 1:
			avisos.append("Grupo consonántico interno: división propuesta por ataque máximo simple.")
		# Una ll intervocálica se reparte como l-l en la escritura.
		cortes.append(ultima.inicio + 1 if ultima.grafia == "ll" else ultima.inicio)
	limites = [0, *cortes, len(palabra)]
	silabas = [palabra[a:b] for a, b in zip(limites, limites[1:])]
	return silabas, limites, avisos


def analizar_palabra(palabra):
	"""Analiza una palabra patrimonial. Los resultados fonéticos son de trabajo."""
	palabra = unicodedata.normalize("NFC", palabra.lower())
	salida = {
		"palabra": palabra, "grafemas": [], "silabas_propuestas": None,
		"silaba_tonica": None, "indice_tonico": None,
		"ipa_segmental": None, "ipa_acentuado": None, "transcripcion_parcial": None, "avisos": []
	}
	avisos = salida["avisos"]
	# La c se admite únicamente como parte del dígrafo ch.
	if not palabra or any(c not in LETRAS and not (c == "c" and palabra[i:i+2] == "ch")
			for i, c in enumerate(palabra)):
		avisos.append("La entrada contiene caracteres ajenos al alfabeto patrimonial configurado.")
		return salida
	partes = unidades(palabra)
	salida["grafemas"] = [u.grafia for u in partes]
	pendientes = sorted({u.grafia for u in partes if u.grafia not in MAPA})
	provisionales = sorted({u.grafia for u in partes if u.grafia in PROVISIONALES})
	if pendientes:
		avisos.append("Sin correspondencia fonética validada para: " + ", ".join(pendientes) + ".")
	if provisionales:
		avisos.append("Correspondencias fonéticas provisionales: " + ", ".join(provisionales) + ".")
	salida["transcripcion_parcial"] = "".join(
		MAPA[u.grafia] if u.grafia in MAPA else "⟨" + u.grafia + "⟩" for u in partes
	)
	if not pendientes:
		salida["ipa_segmental"] = "".join(MAPA[u.grafia] for u in partes)
	silabas, limites, avisos_silabas = silabificar(palabra, partes)
	avisos.extend(avisos_silabas)
	salida["silabas_propuestas"] = silabas
	if silabas:
		indice = max(0, len(silabas) - 2)
		salida["indice_tonico"] = indice
		salida["silaba_tonica"] = silabas[indice]
		inicio_tonico = limites[indice]
		if salida["ipa_segmental"] is not None:
			if inicio_tonico and any(u.inicio < inicio_tonico < u.fin for u in partes):
				avisos.append("El acento cae dentro de una grafía geminada; se conserva el índice silábico.")
			else:
				salida["ipa_acentuado"] = "".join(
					("ˈ" if u.inicio == inicio_tonico else "") + MAPA[u.grafia] for u in partes
				)
	return salida


def analizar_texto(texto):
	"""Devuelve un análisis por palabra, conservando la puntuación aparte."""
	texto = unicodedata.normalize("NFC", texto)
	resultado = []
	for parte in re.findall(r"\w+|[^\w\s]|\s+", texto, flags=re.UNICODE):
		if any(c.isalnum() or c == "_" for c in parte):
			resultado.append(analizar_palabra(parte))
		else:
			resultado.append({"separador": parte})
	return resultado


class Pruebas(unittest.TestCase):
	def test_acento(self):
		r = analizar_palabra("panolti")
		self.assertEqual(r["silabas_propuestas"], ["pa", "nol", "ti"])
		self.assertEqual(r["silaba_tonica"], "nol")
		self.assertEqual(r["ipa_acentuado"], "paˈnolti")

	def test_geminada(self):
		r = analizar_palabra("kalli")
		self.assertEqual(r["silabas_propuestas"], ["kal", "li"])
		self.assertEqual(r["ipa_segmental"], "kalːi")
		self.assertEqual(r["ipa_acentuado"], "ˈkalːi")

	def test_tz(self):
		r = analizar_palabra("tzintlan")
		self.assertEqual(r["silabas_propuestas"], ["tzin", "tlan"])
		self.assertEqual(r["silaba_tonica"], "tzin")
		self.assertEqual(r["ipa_segmental"], "t͡sint͡ɬan")
		self.assertTrue(r["avisos"])  # tl sigue siendo provisional.

	def test_x(self):
		self.assertEqual(analizar_palabra("x")["ipa_segmental"], "ʃ")

	def test_monosilabo(self):
		self.assertEqual(analizar_palabra("atl")["silaba_tonica"], "atl")

	def test_u_y_vocales(self):
		for palabra in ("yaui", "teotl"):
			r = analizar_palabra(palabra)
			self.assertIsNone(r["silabas_propuestas"])
			self.assertTrue(r["avisos"])
		self.assertEqual(analizar_palabra("ua")["ipa_segmental"], "wa")
		self.assertEqual(analizar_palabra("miak")["silabas_propuestas"], ["miak"])
		self.assertEqual(analizar_palabra("miak")["ipa_acentuado"], "ˈmia̯k")
		self.assertEqual(analizar_palabra("kualli")["silabas_propuestas"], ["kual", "li"])
		self.assertEqual(analizar_palabra("kualli")["ipa_acentuado"], "ˈkwalːi")

	def test_desconocido(self):
		self.assertIsNone(analizar_palabra("w")["ipa_segmental"])
		self.assertTrue(analizar_palabra("casa")["avisos"])

	def test_acento_en_geminada(self):
		r = analizar_palabra("akalli")
		self.assertEqual(r["silabas_propuestas"], ["a", "kal", "li"])
		self.assertEqual(r["silaba_tonica"], "kal")

	def test_acento_dentro_de_ll(self):
		r = analizar_palabra("kallipan")
		self.assertEqual(r["silabas_propuestas"], ["kal", "li", "pan"])
		self.assertIsNone(r["ipa_acentuado"])
		self.assertTrue(r["avisos"])

	def test_texto(self):
		r = analizar_texto("panolti, kalli.")
		self.assertEqual(r[0]["palabra"], "panolti")
		self.assertEqual(r[1]["separador"], ",")
		self.assertEqual(r[-2]["palabra"], "kalli")


def principal():
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("texto", nargs="?")
	parser.add_argument("--pruebas", action="store_true")
	args = parser.parse_args()
	if args.pruebas:
		resultado = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Pruebas))
		raise SystemExit(0 if resultado.wasSuccessful() else 1)
	if args.texto is None:
		parser.error("Indica un texto o usa --pruebas.")
	print(json.dumps(analizar_texto(args.texto), ensure_ascii=False, indent=2))


if __name__ == "__main__":
	principal()
