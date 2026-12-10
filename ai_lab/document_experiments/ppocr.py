import re
from pathlib import Path

from PIL import Image

from app.modules.documents.engines import TextPage, Token, bounded_box

ARABIC = re.compile(r"[\u0621-\u064a\u0671-\u06d3]")
ALPHANUMERIC = re.compile(r"(?=.*[a-z])(?=.*\d)[a-z\d._/-]{4,}", re.IGNORECASE | re.ASCII)


def choose_reading(latin: tuple[str, float], arabic: tuple[str, float]) -> tuple[str, float]:
    # Scores only rank OCR hypotheses. They have no business probability interpretation.
    if ALPHANUMERIC.fullmatch(latin[0]) and latin[1] >= 0.65:
        return latin
    if ARABIC.search(arabic[0]) and arabic[1] >= latin[1] * 0.88:
        return arabic
    return latin if latin[1] >= arabic[1] or not ARABIC.search(arabic[0]) else arabic


class PPOCR:
    """PP-OCRv5 mobile detection and two official recognition dictionaries."""

    names = ("PP-OCRv5_mobile_det", "latin_PP-OCRv5_mobile_rec", "arabic_PP-OCRv5_mobile_rec")

    def __init__(self, root: Path, threads: int):
        import cv2
        import numpy as np
        from paddleocr import TextDetection, TextRecognition

        self.cv2 = cv2
        self.np = np
        settings = {"device": "cpu", "enable_mkldnn": False, "cpu_threads": threads}
        det, latin, arabic = self.names
        self.detector = TextDetection(model_name=det, model_dir=str(root / det), **settings)
        self.latin = TextRecognition(model_name=latin, model_dir=str(root / latin), **settings)
        self.arabic = TextRecognition(model_name=arabic, model_dir=str(root / arabic), **settings)

    @staticmethod
    def result(item):
        return item.json["res"]

    def crop(self, source, polygon):
        np, cv2 = self.np, self.cv2
        points = np.array(polygon, dtype=np.float32).reshape(4, 2)
        points = sorted(points, key=lambda point: point[0])
        tl, bl = sorted(points[:2], key=lambda point: point[1])
        tr, br = sorted(points[2:], key=lambda point: point[1])
        width = int(max(np.linalg.norm(tr - tl), np.linalg.norm(br - bl)))
        height = int(max(np.linalg.norm(bl - tl), np.linalg.norm(br - tr)))
        if width < 3 or height < 3:
            return None
        dest = np.array([[0, 0], [width - 1, 0], [width - 1, height - 1], [0, height - 1]], dtype=np.float32)
        matrix = cv2.getPerspectiveTransform(np.array([tl, tr, br, bl]), dest)
        return cv2.warpPerspective(source, matrix, (width, height), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)

    def recognize(self, image: Image.Image, page: int) -> TextPage:
        thumbnail = image.copy()
        thumbnail.thumbnail((1600, 1600))
        source = self.cv2.cvtColor(self.np.asarray(thumbnail), self.cv2.COLOR_RGB2BGR)
        response = self.result(next(iter(self.detector.predict(source, batch_size=1))))
        crops, locations = [], []
        for polygon in response["dt_polys"][:350]:
            rect = self.crop(source, polygon)
            if rect is not None:
                crops.append(rect)
                x, y = zip(*polygon)
                locations.append(bounded_box(min(x), min(y), max(x), max(y), *thumbnail.size))
        tokens = []
        if crops:
            latin = self.latin.predict(crops, batch_size=8)
            arabic = self.arabic.predict(crops, batch_size=8)
            for box, left, right in zip(locations, latin, arabic, strict=True):
                readings = [self.result(left), self.result(right)]
                value, score = choose_reading(*[(item["rec_text"].strip(), item["rec_score"]) for item in readings])
                if value and score >= 0.35:
                    tokens.append(Token(value[:250], box, round(score * 100, 4)))
        # The production parser accepts its two existing engine names. The lab
        # assigns the actual engine in its result contract before using evidence.
        return TextPage(page, "tesseract", tokens, image)
