import os
import time
import cv2
import math
import mediapipe as mp
from djitellopy import Tello

# --- 1. SETUP & SILENCE ERRORS ---
os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;udp"
os.environ["OPENCV_FFMPEG_LOGLEVEL"] = "0"
os.environ["OPENCV_LOG_LEVEL"] = "OFF"

# --- 2. CONFIGURATION ---
w, h = 360, 240       # Resolution
SPEED = 25            # Flight Speed (Safe for indoors)

# MediaPipe Setup
mp_hands = mp.solutions.hands
# max_num_hands=1 prevents confusion if someone else walks by
hands = mp_hands.Hands(max_num_hands=1, min_detection_confidence=0.7)
mp_draw = mp.solutions.drawing_utils

def get_finger_count(img, hand_landmarks, handedness):
    """ 
    Counts fingers while automatically adjusting for Left vs Right hand.
    """
    if not hand_landmarks:
        return 0

    # Tip IDs: Thumb, Index, Middle, Ring, Pinky
    tips = [4, 8, 12, 16, 20]
    fingers = []

    # --- 1. THUMB LOGIC (Complex because it moves sideways) ---
    # We check if the thumb tip is to the "outside" of the knuckle (ip)
    
    # "Right" hand label in MediaPipe usually means it appears on left of screen (Mirror)
    # We use the X coordinates to judge open/closed.
    
    label = handedness.classification[0].label # "Left" or "Right"
    
    thumb_tip_x = hand_landmarks.landmark[tips[0]].x
    thumb_ip_x  = hand_landmarks.landmark[tips[0] - 1].x

    if label == "Right":
        # Right Hand: Thumb is open if Tip is to the LEFT of knuckle (lower X)
        if thumb_tip_x < thumb_ip_x:
            fingers.append(1)
        else:
            fingers.append(0)
    else:
        # Left Hand: Thumb is open if Tip is to the RIGHT of knuckle (higher X)
        if thumb_tip_x > thumb_ip_x:
            fingers.append(1)
        else:
            fingers.append(0)

    # --- 2. FINGERS LOGIC (Simple Up/Down) ---
    # Check if Tip Y is higher (smaller value) than Pip Y
    for id in range(1, 5):
        # Tip < Pip - 2 (Uses the joint below the knuckle for robustness)
        if hand_landmarks.landmark[tips[id]].y < hand_landmarks.landmark[tips[id] - 2].y:
            fingers.append(1)
        else:
            fingers.append(0)

    return fingers.count(1)

# --- 3. MAIN EXECUTION ---
if __name__ == "__main__":
    print("--- JEDI MASTER MODE STARTING ---")
    tello = Tello()
    tello.connect()
    print(f"Battery: {tello.get_battery()}%")

    tello.streamon()
    time.sleep(2)

    # VIDEO FIX
    udp_video_address = 'udp://@0.0.0.0:11111?overrun_nonfatal=1&fifo_size=50000000'
    cap = cv2.VideoCapture(udp_video_address, cv2.CAP_FFMPEG)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 0)

    # TAKEOFF SEQUENCE
    # SAFETY: Ensure you are clear before running this!
    print("Taking off in 3 seconds...")
    # time.sleep(3) 
    tello.takeoff()
    tello.move_up(80) 

    while True:
        ret, frame = cap.read()
        if ret:
            # 1. Image Prep
            img = cv2.resize(frame, (w, h))
            img = cv2.flip(img, 1) # MIRROR MODE (Makes it easier to control)
            img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
            
            # 2. Detect Hand
            results = hands.process(img_rgb)
            
            # Default: Hover (Stop all movement)
            lr, fb, ud, yv = 0, 0, 0, 0
            status = "HOVER"

            if results.multi_hand_landmarks:
                for hand_lms, handedness in zip(results.multi_hand_landmarks, results.multi_handedness):
                    
                    # Draw Skeleton
                    mp_draw.draw_landmarks(img, hand_lms, mp_hands.HAND_CONNECTIONS)
                    
                    # Count Fingers
                    count = get_finger_count(img, hand_lms, handedness)
                    
                    # --- GESTURE CONTROL MAPPING ---
                    if count == 5:
                        status = "STOP / HOVER"
                        # All velocities remain 0
                    
                    elif count == 0:
                        status = "LANDING (FIST)"
                        # Immediate Land (Emergency)
                        tello.land()
                        
                    elif count == 1:
                        status = "FORWARD"
                        fb = SPEED
                    
                    elif count == 2:
                        status = "BACKWARD"
                        fb = -SPEED
                    
                    elif count == 3:
                        status = "UP"
                        ud = SPEED
                    
                    elif count == 4:
                        status = "DOWN"
                        ud = -SPEED

            # 3. Send RC Command
            tello.send_rc_control(lr, fb, ud, yv)

            # 4. Draw HUD
            # Green Box for Status
            cv2.rectangle(img, (0,0), (w, 50), (0,0,0), cv2.FILLED)
            
            # Change text color based on status
            color = (0, 255, 0) # Green
            if "LANDING" in status: color = (0, 0, 255) # Red for danger
            
            cv2.putText(img, f"CMD: {status}", (10, 35), cv2.FONT_HERSHEY_SIMPLEX, 0.8, color, 2)
            
            cv2.imshow("Jedi Master Mode", img)

        # 'q' to Quit
        if cv2.waitKey(1) & 0xFF == ord('q'):
            print("Emergency Stop triggered by Keyboard")
            tello.land()
            break

    # Cleanup
    cap.release()
    try:
        tello.streamoff()
        tello.end()
    except:
        pass
    cv2.destroyAllWindows()