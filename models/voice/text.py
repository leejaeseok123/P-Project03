"""Shared transcript normalization and punctuation sentence splitting."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]

def normalize(text):
    text = re.sub(r"(?m)^\s*(TX|RX)\s+", "", text)
    text = re.sub(r"\([A-Z]{1,5}:\)", " ", text)
    text = re.sub(r"[★●▲■○□◆◇◎△▽☆◯]+", " ", text)
    text = re.sub(r"(?<![a-zA-Z])(?:O{2,}|X{2,})(?![a-zA-Z])", " ", text)
    return re.sub(r"\s+", " ", text).strip()

def split_sentences(chunks):
    buffer, sentences, times = "", [], []
    time = None
    for text, time in chunks:
        buffer = (buffer + " " + normalize(text)).strip()
        consumed = 0
        for match in re.finditer(r"[.!?。！？]+(?=\s|$)", buffer):
            sentences.append(buffer[consumed:match.end()].strip())
            times.append(time)
            consumed = match.end()
        buffer = buffer[consumed:].strip()
    if buffer:
        sentences.append(buffer)
        times.append(time)
    return sentences, times
