import os
import time
import cv2
import numpy as np
from djitellopy import Tello

# --- 1. SETUP ---
os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;udp"
os.environ["OPENCV_FFMPEG_LOGLEVEL"] = "0"
os.environ["OPENCV_LOG_LEVEL"] = "OFF"

# --- 2. CONFIGURATION ---
w, h = 360, 240
pid = [0.6, 0.6, 0]   # Sensitivity
pError = 0

# Range for Body Distance (Larger area because body > face)
fbRange = [15000, 25000]

# === SAFETY CONFIGURATION ===
COLLISION_DISTANCE_STOP = 50      # cm - Stop forward movement
COLLISION_DISTANCE_EMERGENCY = 30  # cm - Emergency stop all movement
MIN_BATTERY_PERCENT = 20           # Auto-land threshold
MIN_BATTERY_TAKEOFF = 30           # Minimum battery to allow takeoff
MAX_FORWARD_SPEED = 30             # cm/s
MAX_YAW_SPEED = 50                 # degrees/s
MIN_HEIGHT = 50                    # cm
MAX_HEIGHT = 250                   # cm
CONNECTION_TIMEOUT = 5             # seconds - no frames received
LOST_TRACKING_TIMEOUT = 30         # seconds - no human detected
BATTERY_CHECK_INTERVAL = 5         # seconds
SEARCH_ROTATION_ANGLE = 45         # degrees per burst
SEARCH_PAUSE_TIME = 2              # seconds between rotations

# Load Face Detection (Only for initial lock)
face_cascade = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalface_default.xml')

# Initialize the Tracker (KCF is fast and reliable for Tello)
try:
    tracker = cv2.TrackerKCF_create()
except AttributeError:
    # Fallback for newer OpenCV versions
    tracker = cv2.legacy.TrackerKCF_create()

tracking_active = False  # State flag: Are we locked on?

# === SAFETY STATE VARIABLES ===
last_frame_time = time.time()
last_detection_time = time.time()
last_battery_check = time.time()
search_rotation_time = 0
emergency_stop = False

def scan_for_face(img):
    """ Scans for a face to initialize the lock """
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    faces = face_cascade.detectMultiScale(gray, 1.1, 4)
    
    best_face = None
    max_area = 0
    
    for (x, y, w_box, h_box) in faces:
        area = w_box * h_box
        if area > max_area:
            max_area = area
            best_face = (x, y, w_box, h_box)
            
    return best_face

def calculate_body_box(face_box, img_w, img_h):
    """ Expands the face box to include the upper body """
    fx, fy, fw, fh = face_box
    
    # Logic: Body is wider than face and below it
    bx = int(fx - fw)  # Move Left to catch shoulders
    by = int(fy)       # Start at face top
    bw = int(fw * 3)   # 3x Width
    bh = int(fh * 4)   # 4x Height (Face + Chest)
    
    # Clamp to screen edges
    bx = max(0, bx)
    by = max(0, by)
    if bx + bw > img_w: bw = img_w - bx
    if by + bh > img_h: bh = img_h - by
    
    return (bx, by, bw, bh)

def track_target(img, box, w, pid, pError):
    """ PID Control for the locked body box """
    x, y, bw, bh = [int(v) for v in box]
    
    # Calculate Center of Body
    cx = x + bw // 2
    cy = y + bh // 2
    area = bw * bh
    
    # --- PID ROTATION ---
    error = cx - w // 2
    speed = pid[0] * error + pid[1] * (error - pError)
    speed = int(np.clip(speed, -MAX_YAW_SPEED, MAX_YAW_SPEED))

    # --- DISTANCE CONTROL ---
    fb = 0
    if area > fbRange[1]:
        fb = -25  # Back up
    elif area < fbRange[0]:
        fb = 25   # Move Forward
    
    # Apply speed limit
    fb = int(np.clip(fb, -MAX_FORWARD_SPEED, MAX_FORWARD_SPEED))
        
    return speed, fb, error, (cx, cy)

def check_collision(tello):
    """ Check ToF sensor for obstacles ahead """
    try:
        distance = tello.get_distance_tof()
        return distance
    except:
        return 500  # Return safe value if sensor fails

def check_height(tello):
    """ Check current height from ground """
    try:
        height = tello.get_height()
        return height
    except:
        return 100  # Return safe value if sensor fails

def enforce_height_limits(tello, current_height):
    """ Enforce height boundaries """
    if current_height < MIN_HEIGHT:
        print(f"⚠️ Too low! ({current_height}cm) - Moving up")
        tello.move_up(20)
        return True
    elif current_height > MAX_HEIGHT:
        print(f"⚠️ Too high! ({current_height}cm) - Moving down")
        tello.move_down(20)
        return True
    return False

def check_battery(tello):
    """ Check battery level and return status """
    try:
        battery = tello.get_battery()
        return battery
    except:
        return 100  # Return safe value if check fails

def draw_safety_info(img, battery, tof_distance, height, time_since_detection):
    """ Draw safety information on screen """
    # Battery indicator
    battery_color = (0, 255, 0) if battery > 40 else (0, 165, 255) if battery > 20 else (0, 0, 255)
    cv2.putText(img, f"Battery: {battery}%", (10, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.5, battery_color, 2)
    
    # ToF Distance indicator
    tof_color = (0, 255, 0) if tof_distance > COLLISION_DISTANCE_STOP else (0, 0, 255)
    cv2.putText(img, f"Distance: {tof_distance}cm", (10, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.5, tof_color, 2)
    
    # Height indicator
    height_color = (0, 255, 0) if MIN_HEIGHT <= height <= MAX_HEIGHT else (0, 165, 255)
    cv2.putText(img, f"Height: {height}cm", (10, 60), cv2.FONT_HERSHEY_SIMPLEX, 0.5, height_color, 2)
    
    # Lost tracking timer
    if time_since_detection > 10:
        time_left = int(LOST_TRACKING_TIMEOUT - time_since_detection)
        cv2.putText(img, f"Auto-land in: {time_left}s", (10, 80), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)
    
    # Collision warning
    if tof_distance < COLLISION_DISTANCE_STOP:
        cv2.putText(img, "COLLISION WARNING!", (w//2 - 80, h//2), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)

def safe_send_rc_control(tello, lr, fb, ud, yaw, tof_distance, height):
    """ Send RC control with safety checks """
    # Collision avoidance
    if tof_distance < COLLISION_DISTANCE_EMERGENCY:
        print("🚨 EMERGENCY STOP - Obstacle too close!")
        tello.send_rc_control(0, 0, 0, 0)
        return False
    elif tof_distance < COLLISION_DISTANCE_STOP and fb > 0:
        print("⚠️ Obstacle detected - Stopping forward movement")
        fb = 0
    
    # Height boundary enforcement
    if height < MIN_HEIGHT and ud < 0:
        print("⚠️ Too low - Preventing descent")
        ud = 0
    elif height > MAX_HEIGHT and ud > 0:
        print("⚠️ Too high - Preventing ascent")
        ud = 0
    
    # Send command
    tello.send_rc_control(lr, fb, ud, yaw)
    return True

# --- 3. MAIN EXECUTION ---
if __name__ == "__main__":
    print("=" * 50)
    print("🚁 SAFETY-ENHANCED HUMAN TRACKER STARTING")
    print("=" * 50)
    
    tello = Tello()
    tello.connect()
    
    battery = check_battery(tello)
    print(f"🔋 Battery: {battery}%")
    
    # Pre-flight safety check
    if battery < MIN_BATTERY_TAKEOFF:
        print(f"❌ Battery too low for takeoff! ({battery}% < {MIN_BATTERY_TAKEOFF}%)")
        print("Please charge the battery before flying.")
        exit(1)
    
    print("\n📋 SAFETY FEATURES ACTIVE:")
    print(f"  ✓ Collision avoidance (ToF sensor)")
    print(f"  ✓ Battery monitoring (auto-land < {MIN_BATTERY_PERCENT}%)")
    print(f"  ✓ Height limits ({MIN_HEIGHT}-{MAX_HEIGHT}cm)")
    print(f"  ✓ Speed limits (Forward: {MAX_FORWARD_SPEED}cm/s, Yaw: {MAX_YAW_SPEED}°/s)")
    print(f"  ✓ Lost tracking timeout ({LOST_TRACKING_TIMEOUT}s)")
    print(f"  ✓ Connection timeout ({CONNECTION_TIMEOUT}s)")
    print("\n⌨️  CONTROLS:")
    print("  SPACEBAR - Emergency hover")
    print("  ESC - Emergency land")
    print("  Q - Normal land\n")

    tello.streamon()
    time.sleep(2)

    # Video Connection
    udp_video_address = 'udp://@0.0.0.0:11111?overrun_nonfatal=1&fifo_size=50000000'
    cap = cv2.VideoCapture(udp_video_address, cv2.CAP_FFMPEG)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 0)

    print("🚀 Taking off...")
    tello.takeoff()
    tello.move_up(90)  # Eye/Chest level
    print("✓ Airborne - Tracking active\n")
    
    last_battery_check = time.time()
    last_frame_time = time.time()
    last_detection_time = time.time()
    search_rotation_time = 0

    try:
        while True:
            timer = cv2.getTickCount()
            ret, frame = cap.read()
            
            if ret:
                img = cv2.resize(frame, (w, h))
                last_frame_time = time.time()
                
                # === SAFETY CHECKS ===
                
                # 1. Battery check (every 5 seconds)
                if time.time() - last_battery_check > BATTERY_CHECK_INTERVAL:
                    battery = check_battery(tello)
                    last_battery_check = time.time()
                    
                    if battery < MIN_BATTERY_PERCENT:
                        print(f"🚨 CRITICAL BATTERY ({battery}%) - EMERGENCY LANDING!")
                        tello.land()
                        break
                
                # 2. ToF collision detection
                tof_distance = check_collision(tello)
                
                # 3. Height check
                current_height = check_height(tello)
                enforce_height_limits(tello, current_height)
                
                # 4. Lost tracking timeout
                time_since_detection = time.time() - last_detection_time
                if time_since_detection > LOST_TRACKING_TIMEOUT:
                    print(f"⚠️ No human detected for {LOST_TRACKING_TIMEOUT}s - Auto-landing")
                    tello.land()
                    break
                
                # Draw safety info
                draw_safety_info(img, battery, tof_distance, current_height, time_since_detection)
                
                # === TRACKING LOGIC ===
                
                # STATE 1: SCANNING (Look for face)
                if not tracking_active:
                    face_box = scan_for_face(img)
                    
                    if face_box:
                        # FOUND USER! Initialize Lock.
                        body_box = calculate_body_box(face_box, w, h)
                        
                        # Initialize KCF Tracker on the Body Box
                        try: 
                            tracker = cv2.TrackerKCF_create()
                        except:
                            tracker = cv2.legacy.TrackerKCF_create()
                            
                        tracker.init(img, body_box)
                        tracking_active = True
                        last_detection_time = time.time()
                        print("🎯 LOCKED ON BODY!")
                        
                    else:
                        # SEARCH MODE: Burst rotation instead of continuous spin
                        current_time = time.time()
                        
                        if current_time - search_rotation_time > SEARCH_PAUSE_TIME:
                            # Rotate in short burst
                            tello.rotate_clockwise(SEARCH_ROTATION_ANGLE)
                            search_rotation_time = current_time
                            print("🔍 Searching... (rotating)")
                        else:
                            # Pause between rotations
                            tello.send_rc_control(0, 0, 0, 0)
                        
                        cv2.putText(img, "SCANNING FOR FACE...", (20, 100), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)

                # STATE 2: LOCKED (Track Body Texture)
                else:
                    success, box = tracker.update(img)
                    
                    if success:
                        # Draw Body Box
                        p1 = (int(box[0]), int(box[1]))
                        p2 = (int(box[0] + box[2]), int(box[1] + box[3]))
                        cv2.rectangle(img, p1, p2, (0, 255, 0), 2, 1)
                        
                        # PID Control
                        yaw_speed, fwd_speed, pError, center = track_target(img, box, w, pid, pError)
                        
                        # Execute Move with safety checks
                        safe_send_rc_control(tello, 0, fwd_speed, 0, yaw_speed, tof_distance, current_height)
                        
                        # Update detection time
                        last_detection_time = time.time()
                        
                        cv2.putText(img, "LOCKED: BODY", (20, 100), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                        cv2.circle(img, center, 5, (0, 255, 0), cv2.FILLED)

                    else:
                        # If tracking fails, go back to scanning
                        print("❌ LOST LOCK!")
                        tracking_active = False 
                        tello.send_rc_control(0, 0, 0, 0)

                # Show Window
                cv2.imshow("Safety-Enhanced Human Tracker", img)
            
            else:
                # No frame received - check connection timeout
                if time.time() - last_frame_time > CONNECTION_TIMEOUT:
                    print("🚨 CONNECTION LOST - Emergency landing!")
                    tello.land()
                    break

            # Keyboard controls
            key = cv2.waitKey(1) & 0xFF
            
            if key == ord('q'):
                print("👤 User requested landing")
                tello.land()
                break
            elif key == 27:  # ESC key
                print("🚨 EMERGENCY LAND!")
                tello.emergency()
                break
            elif key == ord(' '):  # Spacebar
                print("⏸️  EMERGENCY HOVER")
                tello.send_rc_control(0, 0, 0, 0)
                time.sleep(0.5)

    except KeyboardInterrupt:
        print("\n⚠️ Interrupted - Landing safely")
        tello.land()
    
    except Exception as e:
        print(f"\n🚨 ERROR: {e}")
        print("Emergency landing...")
        try:
            tello.land()
        except:
            tello.emergency()
    
    finally:
        print("\n🛬 Shutting down...")
        cap.release()
        try:
            tello.streamoff()
            tello.end()
        except:
            pass
        cv2.destroyAllWindows()
        print("✓ Shutdown complete")
