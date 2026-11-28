"""Lectura de pliegos con Claude Sonnet: los 4 bloques con cita literal y página (constitución II).

Salida estructurada con `output_config.format` = `specs/contracts/extraccion.schema.json`. El system prompt
es estable (cacheable); lo variable (datos del XML y páginas marcadas `[DOC=PCAP pág=12]`) va al final.
`refusal` y `max_tokens` llegan como `LlmRechazo` / `LlmTruncada` desde el cliente.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from functools import cache
from pathlib import Path
from typing import Any

from licitaciones.config import Llm
from licitaciones.extract.pages import Clave, componer
from licitaciones.llm.client import ClienteLlm, RespuestaLlm
from licitaciones.models import ExtraccionPliegos, Licitacion
from licitaciones.texto import euros

CONTRATO = Path(__file__).resolve().parents[2] / "specs" / "contracts" / "extraccion.schema.json"

SYSTEM = """Eres un analista experto en contratación pública española. Lees fragmentos de los pliegos (PCAP, PPT \
y anexos) de UNA licitación y devuelves los datos en el formato JSON indicado.

Reglas obligatorias:
1. Cada dato lleva `cita` (fragmento LITERAL copiado del texto, máximo 300 caracteres), `documento` (PCAP, PPT, \
ANEXO u OTRO) y `pagina`, tomados de los marcadores `[DOC=… pág=N]` que preceden a cada página.
2. Copia la cita carácter a carácter del texto recibido: no corrijas erratas, no resumas, no unas frases de sitios \
distintos. Si una frase cruza un salto de línea, cópiala igualmente.
3. Si un dato no aparece en los fragmentos, devuelve `valor`, `cita`, `documento` y `pagina` a null. No lo deduzcas \
ni lo tomes de los datos del XML: el pliego manda para los 4 bloques.
4. La fórmula de precio (`baremo.formula_precio`) y los umbrales de baja anormal o temeraria \
(`baremo.baja_temeraria`) se copian LITERALMENTE en `valor`, nunca parafraseados. Si la fórmula está en una \
imagen y no en el texto, ponla a null y dilo en `observaciones`.
5. Importes en euros como número sin separador de miles (7099.19). Distingue sin IVA, con IVA y valor estimado.
6. `baremo.criterios`: un elemento por criterio (y por lote si los criterios cambian por lote), con sus puntos y \
`como_se_calcula` literal; `tipo` = automatico (fórmula) o juicio_valor (valoración subjetiva).
7. `cierre.fecha_hora` en formato dd/mm/aaaa hh:mm si el pliego la da; `donde_presentar` = lugar o plataforma.
8. `es_ti.valor` = false solo si, leído el pliego, el objeto claramente no es desarrollo web, software ni IA.
9. `observaciones`: avisos útiles (fórmula en imagen, anexos que faltan, contradicciones entre documentos)."""


@cache
def esquema_contrato() -> dict[str, Any]:
    """El contrato sin las claves de metadatos que no forman parte de la validación."""
    esquema: dict[str, Any] = json.loads(CONTRATO.read_text(encoding="utf-8"))
    return {k: v for k, v in esquema.items() if k not in ("$schema", "title", "description")}


def contexto_xml(lic: Licitacion) -> str:
    def importe(valor: float | None) -> str:
        return euros(valor) if valor is not None else "no consta"

    plazo = lic.fin_plazo_xml.strftime("%d/%m/%Y %H:%M") if lic.fin_plazo_xml else "no consta"
    return (
        f"Expediente: {lic.expediente}\nÓrgano: {lic.organo}\nTítulo: {lic.titulo}\n"
        f"Datos del XML (solo contexto, no los copies): presupuesto sin IVA {importe(lic.importe_sin_iva)}, "
        f"con IVA {importe(lic.importe_con_iva)}, valor estimado {importe(lic.valor_estimado)}, "
        f"fin de plazo {plazo}."
    )


def extraer(
    lic: Licitacion,
    paginas: Mapping[Clave, str],
    seleccion: list[Clave],
    cliente: ClienteLlm,
    config: Llm,
) -> tuple[ExtraccionPliegos, RespuestaLlm] | None:
    """Llama a Sonnet y valida la respuesta contra los modelos. `None` en modo sin IA (y sin caché)."""
    contenido = f"{contexto_xml(lic)}\n\nFragmentos de los pliegos:\n\n{componer(paginas, seleccion)}"
    respuesta = cliente.llamar(
        modelo=config.modelo_extractor,
        system=SYSTEM,
        contenido=contenido,
        esquema=esquema_contrato(),
        max_tokens=config.max_tokens_extractor,
        effort=config.effort_extractor,
    )
    if respuesta is None:
        return None
    return ExtraccionPliegos.model_validate(respuesta.datos), respuesta
