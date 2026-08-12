from djitellopy import Tello
import time

print("--- DIAGNOSTIC FLIGHT TEST ---")

tello = Tello()
tello.connect()

# 1. CHECK VITALS
bat = tello.get_battery()
temp = tello.get_temperature()
print(f"Battery: {bat}%")
print(f"Temp: {temp}°C")

# 2. CHECK IMU (The usual cause of takeoff refusal)
# We try to read the attitude (pitch/roll). If this fails, the IMU is dead.
try:
    pitch = tello.get_pitch()
    print(f"IMU Check - Pitch: {pitch} (Should be near 0)")
except:
    print("❌ CRITICAL ERROR: IMU unresponsive. Calibrate via Phone App.")
    exit()

if bat < 20:
    print("Battery too low. Aborting.")
    exit()

print("--- ATTEMPTING TAKEOFF (5 Seconds) ---")
# 3. SIMPLE FLIGHT
tello.takeoff()
print("Hovering...")
time.sleep(4)

print("Landing...")
tello.land()
print("Test Complete.")