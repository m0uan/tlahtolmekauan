"""Rutas de voz. El sintetizador propio es un componente independiente."""
from flask import Response, request
from .adaptador_fonetico_patrimonial import analizar_texto

try:
	from .sintetizador_patrimonial import sintetizar_wav
except ModuleNotFoundError as exc:
	if exc.name != __package__ + ".sintetizador_patrimonial":
		raise
	sintetizar_wav = None


def registrar_rutas_voz(app):
	@app.get("/api/voz/estado")
	def estado_voz():
		return {"disponible": callable(sintetizar_wav), "idioma": "nahuatl", "voces": ["femenina", "masculina"]}

	@app.post("/api/voz")
	def generar_voz():
		datos = request.get_json(silent=True)
		if not isinstance(datos, dict):
			return {"error": "Solicitud inválida."}, 400
		texto = datos.get("texto")
		if not isinstance(texto, str) or not texto.strip() or len(texto) > 5000:
			return {"error": "Texto vacío o demasiado largo."}, 400
		if datos.get("idioma") != "nahuatl":
			return {"error": "Idioma de voz no disponible."}, 400
		if not callable(sintetizar_wav):
			return {"error": "El sintetizador propio aún no está disponible."}, 503
		voz = datos.get("voz", "femenina")
		if voz not in ("femenina", "masculina"):
			return {"error": "Voz inválida."}, 400
		analisis = analizar_texto(texto)
		# Las transcripciones incompletas requieren revisión. Las propuestas son experimentales.
		if any("palabra" in p and not p.get("ipa_acentuado") for p in analisis):
			return {"error": "La pronunciación requiere revisión."}, 422
		audio = sintetizar_wav(texto, analisis, voz=voz)
		return Response(audio, mimetype="audio/wav", headers={"Cache-Control": "no-store"})
