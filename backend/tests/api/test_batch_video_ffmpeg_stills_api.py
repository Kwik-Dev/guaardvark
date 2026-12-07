"""POST /api/batch-video/ffmpeg/stills — stills to camera-motion clips.

No GPU and no AI model: the route validates the pattern, framing, pan direction and
focus point against the generator's own choices, hands the rest to
ffmpeg_still_video_generator, and answers with one result per still. This is a
fork-only route, so the test is also what keeps a future upstream merge from
dropping it silently.
"""

from __future__ import annotations

import pytest

try:
    from flask import Flask
    from backend.api.batch_video_generation_api import batch_video_bp
    from backend.services import ffmpeg_still_video_generator as ffmpeg_gen
except Exception:
    pytest.skip("Backend modules not available", allow_module_level=True)


@pytest.fixture
def client(monkeypatch):
    app = Flask(__name__)
    app.config.update({"TESTING": True})
    app.register_blueprint(batch_video_bp)
    monkeypatch.setattr(ffmpeg_gen, "ffmpeg_available", lambda: True)
    return app.test_client()


def _record_calls(monkeypatch, results=None):
    """Stand in for the renderer and keep what the route asked it for."""
    calls = {}

    def fake(**kwargs):
        calls.update(kwargs)
        return results if results is not None else [
            {"success": True, "filename": "a_ken_burns_zoom.mp4", "document_id": 42},
        ]

    monkeypatch.setattr(ffmpeg_gen, "generate_still_clip_batch", fake)
    return calls


def test_one_clip_per_still_with_the_camera_settings(client, monkeypatch):
    calls = _record_calls(monkeypatch)

    res = client.post("/api/batch-video/ffmpeg/stills", json={
        "image_paths": ["/tmp/a.png", "/tmp/b.png"],
        "pattern": "ken_burns_pan",
        "duration_s": 4,
        "fps": 30,
        "width": 1920,
        "height": 1080,
        "framing": "native",
        "min_size": "480",
        "focus_x": 0.25,
        "focus_y": 0.8,
        "pan_direction": "random",
    })

    assert res.status_code == 200
    body = res.get_json()
    assert body["success"] is True
    assert body["data"]["created"] == 1
    assert body["data"]["total"] == 1
    assert body["data"]["pattern"] == "ken_burns_pan"
    assert body["data"]["framing"] == "native"
    assert body["data"]["focus"] == {"x": 0.25, "y": 0.8}

    assert calls["image_paths"] == ["/tmp/a.png", "/tmp/b.png"]
    assert calls["pattern"] == "ken_burns_pan"
    assert calls["duration_s"] == 4.0
    assert calls["fps"] == 30
    assert (calls["width"], calls["height"]) == (1920, 1080)
    assert calls["framing"] == "native"
    assert calls["min_size"] == "480"
    assert calls["pan_direction"] == "random"


def test_defaults_are_a_5_second_720p_push_in(client, monkeypatch):
    calls = _record_calls(monkeypatch)

    res = client.post("/api/batch-video/ffmpeg/stills", json={"image_paths": ["/tmp/a.png"]})

    assert res.status_code == 200
    assert calls["pattern"] == "ken_burns_zoom"
    assert calls["duration_s"] == 5.0
    assert (calls["fps"], calls["width"], calls["height"]) == (25, 1280, 720)
    assert calls["framing"] == "fit"
    assert calls["pan_direction"] == "left-to-right"
    assert calls["focus_x"] == 0.5 and calls["focus_y"] == 0.5


def test_the_focus_point_is_clamped_to_the_image(client, monkeypatch):
    calls = _record_calls(monkeypatch)

    res = client.post("/api/batch-video/ffmpeg/stills", json={
        "image_paths": ["/tmp/a.png"], "focus_x": 1.7, "focus_y": -0.2,
    })

    assert res.status_code == 200
    assert calls["focus_x"] == 1.0 and calls["focus_y"] == 0.0


@pytest.mark.parametrize("body,code", [
    ({"pattern": "ken_burns_zoom"}, "MISSING_IMAGES"),
    ({"image_paths": ["/tmp/a.png"], "pattern": "wobble"}, "INVALID_PATTERN"),
    ({"image_paths": ["/tmp/a.png"], "framing": "stretch"}, "INVALID_FRAMING"),
    ({"image_paths": ["/tmp/a.png"], "pan_direction": "sideways"}, "INVALID_PAN_DIRECTION"),
])
def test_a_request_it_cannot_honour_is_refused(client, monkeypatch, body, code):
    _record_calls(monkeypatch)
    res = client.post("/api/batch-video/ffmpeg/stills", json=body)
    assert res.status_code == 400
    assert res.get_json()["error"]["code"] == code


def test_no_ffmpeg_on_the_machine_is_reported_as_such(client, monkeypatch):
    monkeypatch.setattr(ffmpeg_gen, "ffmpeg_available", lambda: False)
    res = client.post("/api/batch-video/ffmpeg/stills", json={"image_paths": ["/tmp/a.png"]})
    assert res.status_code == 500
    body = res.get_json()
    assert body["error"]["code"] == "FFMPEG_NOT_FOUND"
    assert "ffmpeg" in body["error"]["message"]
