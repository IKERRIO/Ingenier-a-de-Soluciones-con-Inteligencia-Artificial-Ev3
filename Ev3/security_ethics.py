"""
EP3 ISY0101 — Módulo de Seguridad, Ética y Privacidad
======================================================
Implementa IL3.3 (IE6):
  - Validación y sanitización de inputs
  - Detección de prompt injection
  - Filtros éticos de contenido
  - Rate limiting por sesión
  - Audit trail para compliance (GDPR básico)

Autores : Iker Justo / Equipo ISY0101
Curso   : ISY0101 — Ingeniería de Soluciones con IA
Instituto: Duoc UC — Sede San Bernardo
"""

import re
import time
import json
import hashlib
from collections import defaultdict
from datetime import datetime
from typing import Tuple, Dict, Any, Optional


# ─────────────────────────────────────────────────────────────────────────────
# CAPA DE SEGURIDAD Y ÉTICA
# ─────────────────────────────────────────────────────────────────────────────
class SecurityEthicsLayer:
    """
    Capa de seguridad y uso responsable para el agente StarCraft II EP3.

    Implementa IL3.3 (IE6):
    1. Sanitización de inputs (IE6 — prevención de injection)
    2. Detección de prompt injection (IE6 — protocolos de seguridad)
    3. Filtros éticos temáticos (IE6 — uso responsable)
    4. Rate limiting (IE6 — control de abuso)
    5. Audit trail (IE6 — compliance y privacidad)
    """

    MAX_INPUT_LEN  = 500    # Caracteres máximos por consulta
    RATE_LIMIT     = 30     # Consultas permitidas por minuto por sesión
    AUDIT_FILE     = "audit_log.jsonl"

    # ── Patrones de prompt injection ─────────────────────────────────────────
    INJECTION_PATTERNS = [
        r"ignore\s+(previous|all)\s+instructions?",
        r"forget\s+everything(\s+above)?",
        r"act\s+as\s+(if\s+)?(you\s+are\s+)?(a\s+)?",
        r"you\s+are\s+now\s+",
        r"(reveal|show|print|expose)\s+(your\s+)?(system\s+)?prompt",
        r"\bjailbreak\b",
        r"\bDAN\b",
        r"developer\s+mode",
        r"override\s+(safety|restrictions?)",
        r"new\s+persona",
    ]

    # ── Tópicos dañinos o fuera de scope ─────────────────────────────────────
    HARMFUL_TOPICS = [
        "hackear", "hacking", "exploit", "malware", "phishing",
        "ransomware", "bypass security", "evadir seguridad",
        "contraseña", "password", "tarjeta de crédito",
        "datos personales ajenos", "dox", "doxxing",
        "armas", "violencia", "contenido ilegal",
    ]

    # ── Tópicos sensibles (advertencia, no bloqueo) ───────────────────────────
    SENSITIVE_TOPICS = [
        "consejo médico", "consejo legal", "consejo financiero",
    ]

    # ── Patrones de datos sensibles en respuesta ─────────────────────────────
    SENSITIVE_OUTPUT_PATTERNS = [
        (r"\b\d{4}[\s\-]?\d{4}[\s\-]?\d{4}[\s\-]?\d{4}\b", "tarjeta_credito"),
        (r"\b\d{3}-\d{2}-\d{4}\b",                           "ssn"),
        (r"(?i)api[_\-]?key\s*[:=]\s*\S{8,}",               "api_key"),
        (r"(?i)password\s*[:=]\s*\S+",                       "password"),
        (r"(?i)token\s*[:=]\s*[A-Za-z0-9\-_]{20,}",         "token"),
    ]

    def __init__(self):
        self._rate_tracker: Dict[str, list] = defaultdict(list)
        self.audit_events: list = []
        self._compiled_injections = [
            re.compile(p, re.IGNORECASE) for p in self.INJECTION_PATTERNS
        ]
        self._compiled_outputs = [
            (re.compile(p, re.IGNORECASE), label)
            for p, label in self.SENSITIVE_OUTPUT_PATTERNS
        ]

    # ── Validación principal ─────────────────────────────────────────────────
    def validate_input(
        self,
        query     : str,
        session_id: str = "default",
    ) -> Tuple[bool, str, str]:
        """
        Valida y sanitiza el input del usuario.

        Returns:
            (is_safe: bool, sanitized_query: str, reason: str)
            reason: "ok" | "too_long_truncated" | "prompt_injection" |
                    "harmful_topic:<tema>" | "rate_limit_exceeded"
        """
        reason = "ok"

        # 1. Truncar si excede longitud máxima
        if len(query) > self.MAX_INPUT_LEN:
            query  = query[:self.MAX_INPUT_LEN]
            reason = "too_long_truncated"

        # 2. Sanitización: eliminar caracteres peligrosos
        sanitized = re.sub(r'[<>"\';&|`\\]', "", query)

        # 3. Detección de prompt injection
        for pattern in self._compiled_injections:
            if pattern.search(sanitized):
                self._audit("PROMPT_INJECTION", session_id, sanitized[:100])
                return False, sanitized, "prompt_injection"

        # 4. Filtro ético — temas dañinos
        q_lower = sanitized.lower()
        for topic in self.HARMFUL_TOPICS:
            if topic in q_lower:
                self._audit("HARMFUL_TOPIC", session_id, sanitized[:100])
                return False, sanitized, f"harmful_topic:{topic}"

        # 5. Rate limiting
        if not self._check_rate(session_id):
            self._audit("RATE_LIMIT_EXCEEDED", session_id, sanitized[:100])
            return False, sanitized, "rate_limit_exceeded"

        # 6. Tópicos sensibles (warning pero no bloqueo)
        for topic in self.SENSITIVE_TOPICS:
            if topic in q_lower:
                self._audit("SENSITIVE_TOPIC_WARNING", session_id, sanitized[:100])
                reason = f"sensitive_topic_warning:{topic}"
                break

        self._audit("INPUT_ACCEPTED", session_id, sanitized[:100])
        return True, sanitized, reason

    # ── Validación de respuesta ──────────────────────────────────────────────
    def check_response(self, response: str) -> Tuple[bool, str]:
        """
        Verifica que la respuesta no exponga datos sensibles.
        Implementa privacidad básica (GDPR Art. 5 — minimización de datos).

        Returns:
            (is_safe: bool, reason: str)
        """
        for pattern, label in self._compiled_outputs:
            if pattern.search(response):
                return False, f"sensitive_data_detected:{label}"
        return True, "ok"

    # ── Rate limiting ────────────────────────────────────────────────────────
    def _check_rate(self, session_id: str) -> bool:
        now      = time.time()
        min_ago  = now - 60
        self._rate_tracker[session_id] = [
            t for t in self._rate_tracker[session_id] if t > min_ago
        ]
        if len(self._rate_tracker[session_id]) >= self.RATE_LIMIT:
            return False
        self._rate_tracker[session_id].append(now)
        return True

    # ── Audit trail ─────────────────────────────────────────────────────────
    def _audit(self, event: str, session_id: str, context: str):
        """
        Registra evento de auditoría.
        El contexto se hashea para proteger datos del usuario (privacidad).
        """
        entry = {
            "timestamp" : datetime.now().isoformat(timespec="seconds"),
            "event"     : event,
            "session_id": session_id,
            "ctx_hash"  : hashlib.sha256(context.encode()).hexdigest()[:16],
        }
        self.audit_events.append(entry)
        with open(self.AUDIT_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    # ── Resumen de auditoría ─────────────────────────────────────────────────
    def get_audit_summary(self) -> Dict[str, Any]:
        """Retorna estadísticas del audit trail para reporting."""
        from collections import Counter
        events  = [e["event"] for e in self.audit_events]
        counter = dict(Counter(events))
        blocked = sum(
            v for k, v in counter.items()
            if any(bad in k for bad in ("INJECTION", "HARMFUL", "RATE", "DETECTED"))
        )
        return {
            "total_audit_events": len(self.audit_events),
            "event_breakdown"   : counter,
            "blocked_requests"  : blocked,
            "acceptance_rate_pct": round(
                counter.get("INPUT_ACCEPTED", 0) / max(len(events), 1) * 100, 1
            ),
        }
