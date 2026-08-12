import logging
import time
import cv2
import numpy as np # Needed for the black screen
from djitellopy import Tello

# --- SETUP ---
tello = Tello()
tello.connect()

# Check Battery
battery = tello.get_battery()
print(f"--- BATTERY: {battery}% ---")
if battery < 50:
    print("⚠️ WARNING: Battery too low for flips! Charge >50%")

# Try to start video, but don't crash if it fails
frame_read = None
try:
    tello.streamon()
    time.sleep(2)
    frame_read = tello.get_frame_read()
except:
    print("⚠️ Video Failed (Firewall). Using BLIND MODE.")

print("--- TAKING OFF IN 3 SECONDS ---")
time.sleep(3)
tello.takeoff()
tello.move_up(30)

print("✅ DRONE AIRBORNE")
print("👉 INSTRUCTION: Click the 'TELLO CONTROLLER' window, then press keys.")

while True:
    # 1. PREPARE IMAGE
    if frame_read:
        # If video works, use it
        try:
            img = frame_read.frame
            img = cv2.resize(img, (360, 240))
        except:
            # Fallback if video frame is corrupt
            img = np.zeros((240, 360, 3), dtype=np.uint8)
    else:
        # IF VIDEO FAILS: Create a black image so you have something to click
        img = np.zeros((240, 360, 3), dtype=np.uint8)
        cv2.putText(img, "BLIND MODE", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        cv2.putText(img, "CLICK ME TO CONTROL", (10, 120), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

    # 2. SHOW WINDOW
    cv2.imshow("TELLO CONTROLLER", img)

    # 3. LISTEN FOR KEYS
    # This function waits 1ms for a key press ON THE WINDOW
    key = cv2.waitKey(1) & 0xFF

    if key == ord('q'): 
        print("LANDING...")
        tello.land()
        break
    
    # 4. FLIP CONTROLS
    elif key == ord('w'):
        print("Doing Front Flip...")
        tello.flip_forward()
    elif key == ord('s'):
        print("Doing Back Flip...")
        tello.flip_back()
    elif key == ord('a'):
        print("Doing Left Flip...")
        tello.flip_left()
    elif key == ord('d'):
        print("Doing Right Flip...")
        tello.flip_right()

tello.streamoff()
cv2.destroyAllWindows()