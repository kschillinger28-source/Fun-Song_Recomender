"""POST /api/ai/recommendations: the app's one AI endpoint."""
from flask import Blueprint, jsonify, request
from pydantic import ValidationError

from schemas import RecommendationRequest
from services.ai_service import AIServiceError, recommend_songs

bp = Blueprint("ai", __name__, url_prefix="/api/ai")


def _field_errors(exc: ValidationError) -> dict:
    return {".".join(str(p) for p in e["loc"]) or "body": e["msg"] for e in exc.errors()}


@bp.post("/recommendations")
def recommendations():
    try:
        req = RecommendationRequest.model_validate(request.get_json(silent=True) or {})
    except ValidationError as exc:
        return jsonify(error="Invalid request", fields=_field_errors(exc)), 400

    try:
        result = recommend_songs(req)
    except AIServiceError as exc:
        return jsonify(error=exc.message), exc.status

    return jsonify(result.model_dump()), 200
