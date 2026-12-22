"""Conversión experimental de español mexicano a símbolos para el sintetizador.

Usa reglas ortográficas propias, sin modelos externos. La pronunciación
requiere validación auditiva. Números y abreviaturas deben escribirse con letras.
"""
import re
import unicodedata

VOCALES = "aeiou"
DEBILES = "iu"
TILDADAS = "íú"
NORMAL = str.maketrans("áéíóúü", "aeiouu")
LETRAS = "aáeéiíoóuúübcdfghjklmnñpqrstvwxyz"


def _nucleos(letras):
	grupos = []
	for i, c in enumerate(letras):
		if c == "u" and i and letras[i-1] in "gq" and letras[i+1:i+2] in ("e", "é", "i", "í"):
			continue
		if c not in VOCALES + "áéíóúü":
			continue
		unir = False
		if grupos and grupos[-1][-1] == i - 1:
			previo = letras[grupos[-1][-1]]
			a, b = previo.translate(NORMAL), c.translate(NORMAL)
			if previo not in TILDADAS and c not in TILDADAS:
				unir = (a != b and (a in DEBILES or b in DEBILES)
					and len(grupos[-1]) < 3)
		if unir:
			grupos[-1].append(i)
		else:
			grupos.append([i])
	return grupos


def analizar_palabra_es(palabra):
	palabra = unicodedata.normalize("NFC", palabra.lower())
	if not palabra or any(c not in LETRAS for c in palabra):
		raise ValueError("La palabra española contiene caracteres sin resolver.")
	# Cada token conserva su posición para asociar el acento a la vocal.
	tokens = []
	i = 0
	while i < len(palabra):
		c = palabra[i]
		par = palabra[i:i+2]
		sig = palabra[i+2:i+3]
		if par in ("qu", "gu") and sig in ("e", "é", "i", "í"):
			tokens.append(("k" if par == "qu" else "ɡ", i))
			i += 2
			continue
		if par == "gü":
			tokens.extend((("ɡ", i), ("w", i+1)))
			i += 2
			continue
		if par in ("ch", "ll", "rr"):
			tokens.append(({"ch":"t͡ʃ", "ll":"ʝ", "rr":"r"}[par], i))
			i += 2
			continue
		siguiente = palabra[i+1:i+2]
		if c in VOCALES + "áéíóúü":
			f = c.translate(NORMAL)
		elif c == "h":
			i += 1
			continue
		elif c == "c":
			f = "s" if siguiente in ("e", "é", "i", "í") else "k"
		elif c == "g":
			f = "x" if siguiente in ("e", "é", "i", "í") else "ɡ"
		elif c == "x" and (palabra.startswith(("méxic", "mexic", "oaxac"))):
			f = "x"
		elif c == "r":
			f = "r" if i == 0 or palabra[i-1] in "nls" else "ɾ"
		elif c == "y":
			f = "i" if i == len(palabra)-1 else "ʝ"
		else:
			f = {"b":"b", "v":"b", "d":"d", "f":"f", "j":"x", "k":"k",
				"l":"l", "m":"m", "n":"n", "ñ":"ɲ", "p":"p", "s":"s",
				"t":"t", "w":"w", "z":"s", "x":"ks", "q":"k"}[c]
		tokens.append((f, i))
		i += 1
	grupos = _nucleos(palabra)
	if not grupos:
		if palabra == "y":
			return {"palabra": palabra, "ipa_acentuado": "ˈi"}
		raise ValueError("No se encontró una vocal en " + palabra + ".")
	acentos = [i for i, c in enumerate(palabra) if c in "áéíóú"]
	if acentos:
		objetivo = acentos[0]
		grupo = next((g for g in grupos if objetivo in g), None)
		if grupo is None:
			raise ValueError("Acento sin vocal en " + palabra + ".")
	else:
		indice = max(0, len(grupos)-2) if palabra[-1] in "aeiounsü" else len(grupos)-1
		grupo = grupos[indice]
		objetivo = next((j for j in grupo if palabra[j] in "aeoáéó"), grupo[-1])
	deslizamientos = {}
	for grupo in grupos:
		if len(grupo) > 1:
			nucleo = next((j for j in grupo if palabra[j] in "áéíóú"), None)
			if nucleo is None:
				nucleo = next((j for j in grupo if palabra[j] in "aeo"), grupo[-1])
			for j in grupo:
				if j != nucleo and palabra[j] in "iuü":
					deslizamientos[j] = "j" if palabra[j] == "i" else "w"
	ipa = "".join(("ˈ" if pos == objetivo else "") + deslizamientos.get(pos, f) for f, pos in tokens)
	return {"palabra": palabra, "ipa_acentuado": ipa}


def analizar_texto_es(texto):
	texto = unicodedata.normalize("NFC", texto)
	resultado = []
	for parte in re.findall(r"[^\W\d_]+|\d+|[^\w\s]|\s+|_", texto, re.UNICODE):
		if parte.isalpha():
			resultado.append(analizar_palabra_es(parte))
		elif parte.isdigit() or parte == "_":
			raise ValueError("Escribe las cifras con letras para generar el audio.")
		else:
			resultado.append({"separador": parte})
	return resultado
