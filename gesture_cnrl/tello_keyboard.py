import os
import time
import cv2
from djitellopy import Tello

# --- 1. SETUP & SILENCE ERRORS ---
os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;udp"
os.environ["OPENCV_FFMPEG_LOGLEVEL"] = "0"
os.environ["OPENCV_LOG_LEVEL"] = "OFF"

# --- 2. CONFIGURATION ---
SPEED = 50            # Flight speed (0-100)
ROT_SPEED = 60        # Rotation speed (faster is usually better for turning)
w, h = 480, 360       # Window size

# --- 3. MAIN EXECUTION ---
if __name__ == "__main__":
    print("--- KEYBOARD CONTROL STARTING ---")
    print("Controls: W/A/S/D (Move), Q/E (Turn), R/F (Up/Down)")
    print("T = Takeoff, L = Land")
    
    tello = Tello()
    tello.connect()
    print(f"Battery: {tello.get_battery()}%")

    tello.streamon()
    time.sleep(2)

    # VIDEO FIX (Direct UDP connection)
    udp_video_address = 'udp://@0.0.0.0:11111?overrun_nonfatal=1&fifo_size=50000000'
    cap = cv2.VideoCapture(udp_video_address, cv2.CAP_FFMPEG)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 0)

    print("READY TO FLY. CLICK THE VIDEO WINDOW FIRST!")

    while True:
        # 1. Read Video Frame
        ret, frame = cap.read()
        if ret:
            img = cv2.resize(frame, (w, h))
            
            # 2. Keyboard Input Handler
            # We reset velocities to 0 every loop (Safety: Stop if no key pressed)
            lr, fb, ud, yv = 0, 0, 0, 0
            
            # Wait 1ms for key press
            key = cv2.waitKey(1) & 0xFF 

            # --- KEY MAPPINGS ---
            if key == ord('w'):
                fb = SPEED
            elif key == ord('s'):
                fb = -SPEED
            
            if key == ord('a'):
                lr = -SPEED
            elif key == ord('d'):
                lr = SPEED
            
            if key == ord('r'): # Rise
                ud = SPEED
            elif key == ord('f'): # Fall
                ud = -SPEED
            
            if key == ord('e'): # Rotate Right
                yv = ROT_SPEED
            elif key == ord('q'): # Rotate Left
                yv = -ROT_SPEED
            
            if key == ord('t'):
                tello.takeoff()
            
            if key == ord('l'):
                tello.land()

            if key == 27: # ESC Key
                print("Emergency Stop!")
                tello.land()
                break

            # 3. Send Commands
            # Only send if we are actually flying (battery > 0 is a proxy check)
            # This prevents sending 0,0,0,0 when drone is on the ground
            tello.send_rc_control(lr, fb, ud, yv)

            # 4. HUD (Heads Up Display)
            # Show current speed commands on screen
            cv2.putText(img, f"BAT: {tello.get_battery()}%", (10, 30), cv2.FONT_HERSHEY_PLAIN, 1, (0, 255, 255), 1)
            cv2.putText(img, f"F/B: {fb} L/R: {lr}", (10, 50), cv2.FONT_HERSHEY_PLAIN, 1, (255, 255, 255), 1)
            cv2.putText(img, f"UP: {ud} YAW: {yv}", (10, 70), cv2.FONT_HERSHEY_PLAIN, 1, (255, 255, 255), 1)

            cv2.imshow("Keyboard Control", img)

    # Cleanup
    cap.release()
    try:
        tello.streamoff()
        tello.end()
    except:
        pass
    cv2.destroyAllWindows()