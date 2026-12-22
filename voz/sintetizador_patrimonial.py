"""Síntesis experimental por formantes. Sin modelos ni servicios externos.

Las frecuencias y duraciones son parámetros iniciales de ingeniería.
Requieren calibración auditiva con hablantes de náhuatl patrimonial.
"""
import array
import io
import math
import random
import sys
import wave

FRECUENCIA = 22050
# Tono tónico, tono átono y escala de formantes de cada perfil.
PERFILES = {
	"masculina": (125.0, 112.0, 1.0),
	"femenina": (220.0, 190.0, 1.12),
}
VOCALES = {
	"a": (730, 1090, 2440),
	"e": (530, 1840, 2480),
	"i": (270, 2290, 3010),
	"o": (570, 840, 2410),
	"u": (300, 870, 2240),
	"ia̯": (270, 2290, 3010),
}
# Duración en segundos, tipo de excitación y lugar aproximado.
CONSONANTES = {
	"m": (.085, "nasal", 0),
	"n": (.075, "nasal", 1),
	"l": (.075, "lateral", 1),
	"k": (.065, "oclusiva", 2),
	"p": (.065, "oclusiva", 0),
	"t": (.065, "oclusiva", 1),
	"h": (.075, "aspirada", 2),
	"ʃ": (.115, "fricativa", 1),
	"s": (.105, "fricativa", 0),
	"t͡s": (.105, "africada", 0),
	"t͡ʃ": (.115, "africada", 1),
	"t͡ɬ": (.115, "africada", 2),
	"lː": (.145, "lateral", 1),
	"b": (.065, "sonora", 0),
	"d": (.060, "sonora", 1),
	"ɡ": (.065, "sonora", 2),
	"f": (.095, "fricativa", 0),
	"x": (.095, "fricativa", 2),
	"ɲ": (.085, "nasal", 1),
	"ɾ": (.035, "vibrante", 1),
	"r": (.105, "vibrante", 1),
	"ʝ": (.070, "aproximante", 1),
	"w": (.050, "glide_u", 2),
	"j": (.050, "glide_i", 1),
}
# Ancho de banda de los resonadores.
ANCHOS = (90, 120, 180)
TABLA_VOZ = tuple(
	sum(math.sin(2 * math.pi * i / 2048 * k) / (k ** 1.15) for k in range(1, 19))
	for i in range(2048)
)


def _fonemas(ipa):
	"""Separa los símbolos admitidos y conserva la marca de acento."""
	orden = sorted((*VOCALES, *CONSONANTES, "ˈ"), key=len, reverse=True)
	i = 0
	while i < len(ipa):
		for simbolo in orden:
			if ipa.startswith(simbolo, i):
				yield simbolo
				i += len(simbolo)
				break
		else:
			raise ValueError("Símbolo fonético pendiente de implementar: " + ipa[i])


class Resonador:
	def __init__(self):
		self.anterior = 0.0
		self.previo = 0.0

	def paso(self, entrada, centro, ancho):
		r = math.exp(-math.pi * ancho / FRECUENCIA)
		a = 2 * r * math.cos(2 * math.pi * centro / FRECUENCIA)
		salida = (1 - r) * entrada + a * self.anterior - r * r * self.previo
		self.previo, self.anterior = self.anterior, salida
		return salida


def _renderizar_palabra(ipa, rng, perfil):
	tono_tonico, tono_atono, escala_formantes = perfil
	fonemas = list(_fonemas(ipa))
	segmentos = []
	tonico = False
	for f in fonemas:
		if f == "ˈ":
			tonico = True
			continue
		segmentos.append((f, tonico))
		if f in VOCALES:
			tonico = False
	filtros = [Resonador() for _ in range(3)]
	muestras = []
	fase = 0.0
	ultimo_ruido = 0.0
	for pos, (f, acento) in enumerate(segmentos):
		es_vocal = f in VOCALES
		duracion, tipo, lugar = ((.145 if acento else .115, "vocal", 0) if f == "ia̯" else
			(.115 if acento else .085, "vocal", 0)) if es_vocal else CONSONANTES[f]
		n = round(duracion * FRECUENCIA)
		vecino = next((VOCALES[g] for g, _ in segmentos[pos+1:] if g in VOCALES), VOCALES["a"])
		anterior = next((VOCALES[g] for g, _ in reversed(segmentos[:pos]) if g in VOCALES), vecino)
		for j in range(n):
			t = j / max(1, n - 1)
			# Transición breve para evitar discontinuidades en los límites.
			envolvente = min(1.0, j / 110, (n - 1 - j) / 110)
			f0 = (tono_tonico if acento else tono_atono) * (1 - .08 * t)
			fase = (fase + f0 / FRECUENCIA) % 1.0
			# Fuente periódica suavizada con pocos armónicos.
			voz = TABLA_VOZ[int(fase * 2048) % 2048]
			ruido = rng.uniform(-1, 1)
			agudo = ruido - .85 * ultimo_ruido
			ultimo_ruido = ruido
			if tipo == "vocal":
				formantes = VOCALES[f]
				if f == "ia̯":
					mezcla_diptongo = max(0.0, min(1.0, (t - .35) / .65))
					formantes = tuple(a * (1 - mezcla_diptongo) + b * mezcla_diptongo
						for a, b in zip(VOCALES["i"], VOCALES["a"]))
				entrada = voz
				ganancia = 1.0
			elif tipo in ("glide_u", "glide_i", "aproximante", "vibrante"):
				formantes = (VOCALES["u"] if tipo == "glide_u" else
					VOCALES["i"] if tipo in ("glide_i", "aproximante") else (300, 1600, 2500))
				entrada = voz
				if tipo == "vibrante":
					entrada *= (0.12 if tipo == "vibrante" and
						(math.sin(2 * math.pi * 28 * j / FRECUENCIA) > .72) else 1)
				ganancia = .65
			elif tipo in ("nasal", "lateral"):
				formantes = (250, 1000 if tipo == "nasal" else 1200, 2500)
				entrada = voz
				ganancia = .45 if tipo == "nasal" else .6
			elif tipo == "sonora":
				formantes = ((500, 2400, 3400) if lugar == 1 else
					(900, 3500, 5000) if lugar == 0 else (700, 1800, 3000))
				entrada = voz * .12 + (agudo * .5 if .70 < t < .90 else 0)
				ganancia = .7
			else:
				formantes = ((500, 2400, 3400) if lugar == 1 else
					(900, 3500, 5000) if lugar == 0 else (700, 1800, 3000))
				if tipo == "oclusiva":
					entrada = agudo if .65 < t < .85 else 0.0
				elif tipo == "africada":
					entrada = agudo if t > .35 else 0.0
				elif tipo == "aspirada":
					entrada = ruido * .35
					formantes = vecino
				else:
					entrada = agudo
				ganancia = .55
			valor = 0.0
			for k, (filtro, centro, ancho) in enumerate(zip(filtros, formantes, ANCHOS)):
				# Acerca el inicio y final vocálicos al contexto vecino.
				if es_vocal:
					mezcla = max(0, 1 - t / .18) * .25
					centro = centro * (1 - mezcla) + anterior[k] * mezcla
				valor += filtro.paso(entrada, centro * escala_formantes, ancho) / (1 + k)
			muestras.append(valor * ganancia * max(0, envolvente))
	return muestras


def sintetizar_wav(texto, analisis, voz="femenina"):
	"""Devuelve WAV mono PCM16 a partir de análisis del adaptador patrimonial."""
	if voz not in PERFILES:
		raise ValueError("Perfil de voz desconocido.")
	perfil = PERFILES[voz]
	rng = random.Random(41)
	muestras = []
	for parte in analisis:
		if "separador" in parte:
			separador = parte["separador"]
			if not separador.isspace():
				muestras.extend([0.0] * int(FRECUENCIA * .09))
			continue
		ipa = parte.get("ipa_acentuado")
		if not ipa:
			raise ValueError("Hay una palabra sin pronunciación resuelta.")
		muestras.extend(_renderizar_palabra(ipa, rng, perfil))
		muestras.extend([0.0] * int(FRECUENCIA * .065))
	if not muestras:
		raise ValueError("No hay palabras para sintetizar.")
	pico = max(abs(v) for v in muestras)
	if pico < 1e-9:
		raise ValueError("La síntesis no produjo señal.")
	pcm = array.array("h", (round(v * 26000 / pico) for v in muestras))
	if sys.byteorder != "little":
		pcm.byteswap()
	memoria = io.BytesIO()
	with wave.open(memoria, "wb") as wav:
		wav.setnchannels(1)
		wav.setsampwidth(2)
		wav.setframerate(FRECUENCIA)
		wav.writeframes(pcm.tobytes())
	return memoria.getvalue()


if __name__ == "__main__":
	import argparse
	from .adaptador_fonetico_patrimonial import analizar_texto
	parser = argparse.ArgumentParser(description="Genera un WAV experimental.")
	parser.add_argument("texto")
	parser.add_argument("salida")
	parser.add_argument("--voz", choices=PERFILES, default="femenina")
	args = parser.parse_args()
	analisis = analizar_texto(args.texto)
	with open(args.salida, "wb") as archivo:
		archivo.write(sintetizar_wav(args.texto, analisis, voz=args.voz))
