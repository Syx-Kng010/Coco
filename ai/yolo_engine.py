"""CPU-only YOLOv8n ONNX detector; imports stay optional for the CLI harness."""
from threading import Lock

from config.settings import ROOT

LABELS = "person,bicycle,car,motorcycle,airplane,bus,train,truck,boat,traffic light,fire hydrant,stop sign,parking meter,bench,bird,cat,dog,horse,sheep,cow,elephant,bear,zebra,giraffe,backpack,umbrella,handbag,tie,suitcase,frisbee,skis,snowboard,sports ball,kite,baseball bat,baseball glove,skateboard,surfboard,tennis racket,bottle,wine glass,cup,fork,knife,spoon,bowl,banana,apple,sandwich,orange,broccoli,carrot,hot dog,pizza,donut,cake,chair,couch,potted plant,bed,dining table,toilet,tv,laptop,mouse,remote,keyboard,cell phone,microwave,oven,toaster,sink,refrigerator,book,clock,vase,scissors,teddy bear,hair drier,toothbrush".split(",")
VI = dict(zip(
    "person,bicycle,car,motorcycle,bird,cat,dog,backpack,umbrella,bottle,cup,bowl,banana,apple,orange,chair,couch,bed,tv,laptop,mouse,remote,keyboard,cell phone,book,clock,scissors,teddy bear,toothbrush".split(","),
    "người,xe đạp,ô tô,xe máy,chim,mèo,chó,ba lô,ô,chai,cốc,bát,chuối,táo,cam,ghế,ghế sofa,giường,tivi,laptop,chuột máy tính,điều khiển,bàn phím,điện thoại,sách,đồng hồ,kéo,gấu bông,bàn chải".split(",")))
VI["bus"] = "xe buýt"


class YoloDetector:
    def __init__(self, model=ROOT / "models/vision/yolov8n.onnx"):
        import cv2
        self.cv2 = cv2
        cv2.setNumThreads(4)
        self.net = cv2.dnn.readNetFromONNX(str(model))
        self.net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
        self.net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
        self.lock = Lock()

    def detect(self, image_bytes):
        import numpy as np
        cv2 = self.cv2
        frame = cv2.imdecode(np.frombuffer(image_bytes, dtype=np.uint8), cv2.IMREAD_COLOR)
        if frame is None or max(frame.shape[:2]) > 1920:
            raise ValueError("Expected a JPEG frame of at most 1920 pixels per side")
        height, width = frame.shape[:2]
        side = max(height, width)
        square = np.zeros((side, side, 3), dtype=np.uint8)
        square[:height, :width] = frame
        blob = cv2.dnn.blobFromImage(square, 1 / 255, (640, 640), swapRB=True)
        with self.lock:
            self.net.setInput(blob)
            rows = np.squeeze(self.net.forward()).T
        boxes, scores, classes = [], [], []
        for row in rows:
            class_id = int(np.argmax(row[4:]))
            score = float(row[4 + class_id])
            if score < .5:
                continue
            cx, cy, bw, bh = (row[:4] * side / 640).tolist()
            boxes.append([cx - bw / 2, cy - bh / 2, bw, bh])
            scores.append(score)
            classes.append(class_id)
        # Offset by class so overlapping objects from different classes survive NMS.
        nms_boxes = [[x + classes[i] * side * 2, y, w, h] for i, (x, y, w, h) in enumerate(boxes)]
        kept = cv2.dnn.NMSBoxes(nms_boxes, scores, .5, .45)
        detections = []
        for index in np.asarray(kept).flatten()[:32]:
            x, y, w, h = boxes[index]
            label = LABELS[classes[index]]
            detections.append({"label": VI.get(label, label), "confidence": scores[index],
                               "bbox": [max(0., x / width), max(0., y / height),
                                        min(1., (x + w) / width), min(1., (y + h) / height)]})
        return detections
