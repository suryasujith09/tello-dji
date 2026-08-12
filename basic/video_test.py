import os
# 1. SILENCE THE NOISY ERRORS
# We set these environment variables before importing cv2 to stop the "h264" spam.
os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;udp"
os.environ["OPENCV_FFMPEG_LOGLEVEL"] = "0"
os.environ["OPENCV_LOG_LEVEL"] = "OFF"

from djitellopy import Tello
import cv2
import time
import logging


# Turn off Tello's own debug prints so the console stays clean
Tello.LOGGER.setLevel(logging.ERROR)

def run_tello_stream():
    print("\n--- TELLO VIDEO STREAM STARTING ---")
    tello = Tello()

    # Variables for the video capture
    cap = None

    try:
        # 2. CONNECT TO DRONE
        print("[1/4] Connecting to drone...")
        tello.connect()
        print(f"[SUCCESS] Connected! Battery: {tello.get_battery()}%")

        # 3. START VIDEO MODE
        print("[2/4] Enabling video stream...")
        tello.streamon()
        
        # Wait a moment for the drone to warm up the video feed
        time.sleep(2)

        # 4. OPEN VIDEO WITH OPENCV DIRECTLY (Bypassing the buggy library)
        # We use a special URL to listen to the raw UDP video data
        print("[3/4] Opening video window...")
        udp_video_address = 'udp://@0.0.0.0:11111?overrun_nonfatal=1&fifo_size=50000000'
        cap = cv2.VideoCapture(udp_video_address, cv2.CAP_FFMPEG)

        # Optimize: Set buffer size to 0 to prevent lag
        cap.set(cv2.CAP_PROP_BUFFERSIZE, 0)

        if not cap.isOpened():
            print("[ERROR] Could not open video stream.")
            return

        print("[4/4] Stream Live! Press 'q' to exit.")

        # 5. THE MAIN LOOP
        while True:
            ret, frame = cap.read()
            
            if ret:
                # Resize the image slightly for smoother performance (optional)
                # frame = cv2.resize(frame, (960, 720))
                
                cv2.imshow("Tello Live Feed", frame)

            # Check for 'q' key press to quit
            if cv2.waitKey(1) & 0xFF == ord('q'):
                print("Exiting...")
                break

    except Exception as e:
        print(f"\n[CRITICAL ERROR]: {e}")
        print("Check if Tello WiFi is connected and Firewall is OFF.")

    finally:
        # 6. SAFE CLEANUP (Prevents the 'Port in Use' error)
        print("Cleaning up connections...")
        if cap:
            cap.release()
        
        try:
            tello.streamoff()
            tello.end() # Releases the control port
        except:
            pass
        
        cv2.destroyAllWindows()
        print("--- DISCONNECTED SAFELY ---")

if __name__ == "__main__":
    run_tello_stream()