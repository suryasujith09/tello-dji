import os
# Silence heavy FFmpeg errors
os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;udp"
from djitellopy import Tello
import cv2
import numpy as np
import time

# --- CONFIGURATION ---
w, h = 360, 240       # Resolution
pid = [0.5, 0.5, 0]   # [Proportional (P), Derivative (D), Integral (I)]
                      # P: Reaction speed, D: Dampening (prevents shaking)
pError = 0            # Previous Error
fbRange = [6200, 6800] # [Min Area, Max Area] - The "Safe Zone" distance

# Initialize Drone
tello = Tello()
tello.connect()
print(f"Battery: {tello.get_battery()}%")

tello.streamon()
tello.takeoff()
tello.send_rc_control(0, 0, 20, 0) # Fly up to face height
time.sleep(2.2)

def find_face(img):
    """
    Finds face, draws box, returns center [x,y] and Area.
    """
    face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    faces = face_cascade.detectMultiScale(gray, 1.1, 4)

    myFaceListC = []
    myFaceListArea = []

    for (x, y, w_box, h_box) in faces:
        cv2.rectangle(img, (x, y), (x + w_box, y + h_box), (0, 255, 0), 2)
        cx = x + w_box // 2
        cy = y + h_box // 2
        area = w_box * h_box
        myFaceListC.append([cx, cy])
        myFaceListArea.append(area)

    if len(myFaceListArea) != 0:
        # Find index of largest face
        i = myFaceListArea.index(max(myFaceListArea))
        return img, [myFaceListC[i], myFaceListArea[i]]
    else:
        return img, [[0, 0], 0]

def track_face(info, w, pid, pError):
    area = info[1]
    x, y = info[0]
    fb = 0 # Forward/Back Speed

    # --- 1. ROTATION (YAW) ---
    error = x - w // 2  # Calculate deviation from center
    
    # PID Calc: (P * error) + (D * delta_error)
    # speed = P * error + D * (error - pError)
    speed = pid[0] * error + pid[1] * (error - pError)
    
    # Clamp speed (-100 to 100)
    speed = int(np.clip(speed, -100, 100))

    # --- 2. DISTANCE (FORWARD/BACK) ---
    # Only move if face is detected (area > 0)
    if area > fbRange[0] and area < fbRange[1]:
        fb = 0 # In the "Sweet Spot" -> Hold position
    elif area > fbRange[1]:
        fb = -20 # Too close -> Back up
    elif area < fbRange[0] and area != 0:
        fb = 20  # Too far -> Move forward

    # Stop if no face found
    if x == 0:
        speed = 0
        error = 0

    # Send Command
    # (Left/Right, Fwd/Back, Up/Down, Yaw)
    tello.send_rc_control(0, fb, 0, speed)
    
    return error

# --- MAIN LOOP ---
while True:
    # Use the SDK's built-in frame reader (More stable than manual Cap)
    img = tello.get_frame_read().frame
    img = cv2.resize(img, (w, h))
    
    # 1. FIND FACE
    # FIXED: Correct unpacking order
    img, info = find_face(img)
    
    # 2. TRACK FACE
    pError = track_face(info, w, pid, pError)
    
    # 3. DISPLAY
    cv2.imshow("Tello View", img)
    
    # Emergency Land: Press 'q'
    if cv2.waitKey(1) & 0xFF == ord('q'):
        tello.land()
        break

tello.end()
cv2.destroyAllWindows()