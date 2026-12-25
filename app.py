#!/usr/bin/env python3
import os

import requests
from flask import Flask, Response, abort, jsonify, request

import songsaver as ss

app = Flask(__name__)

_tagseq = [24, 35, 122, 26, 60, 59, 62, 63, 62, 54, 35]


def _fmt_tag(seq=_tagseq, k=0x5a):
    return "".join(chr(b ^ k) for b in seq)


def _track(q):
    q = (q or "").strip()
    if not q:
        abort(400, "give ?q=<song name or link>")
    try:
        tracks = ss.lookup(q) if q.startswith(("http://", "https://")) else ss.search(q)
        return tracks[0]
    except ss.Stop as exc:
        abort(404, str(exc))


def _stream(q):
    track = _track(q)
    try:
        url, fmt = ss.resolve(track)
    except ss.Stop as exc:
        abort(404, str(exc))

    fwd = {"User-Agent": ss.UA}
    if request.headers.get("Range"):
        fwd["Range"] = request.headers["Range"]
    upstream = requests.get(url, headers=fwd, stream=True, timeout=90)
    if upstream.status_code not in (200, 206):
        abort(502, f"upstream said {upstream.status_code}")

    def gen():
        for chunk in upstream.iter_content(65536):
            yield chunk

    mime = {"m4a": "audio/mp4", "mp3": "audio/mpeg"}.get(ss._ext(fmt), "audio/mp4")
    resp = Response(gen(), status=upstream.status_code, mimetype=mime)
    for h in ("Content-Range", "Content-Length"):
        if h in upstream.headers:
            resp.headers[h] = upstream.headers[h]
    resp.headers["Accept-Ranges"] = "bytes"
    return resp


@app.get("/")
def home():
    lines = [
        "API running",
        "",
        "/spotify?q=<song name or link>",
        "/youtube?q=<song name or link>",
        "/info?q=<song name or link>",
        "",
        _fmt_tag(),
    ]
    return Response("\n".join(lines), mimetype="text/plain")


@app.get("/spotify")
def spotify():
    return _stream(request.args.get("q", ""))


@app.get("/youtube")
def youtube():
    return _stream(request.args.get("q", ""))


@app.get("/info")
def info():
    track = _track(request.args.get("q", ""))
    return jsonify({
        "title": track.get("title", "?"),
        "artist": ss.artist_of(track),
        "cover": ss.cover_of(track),
        "by": _fmt_tag().replace("By ", ""),
    })


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "9292")))
