from djitellopy import Tello
import time

# 1. Initialize and Connect
print("Connecting to Tello...")
tello = Tello()

try:
    tello.connect()
    print("Connection Successful!")
except Exception as e:
    print(f"Connection Failed: {e}")
    exit()

# 2. Battery Monitoring Loop
print("--- BATTERY MONITOR STARTED ---")
print("Press CTRL+C to stop.")

try:
    while True:
        # Get current battery level
        battery = tello.get_battery()
        
        # Color-coded output logic
        status = ""
        if battery > 50:
            status = "✅ GOOD (Safe for Flips)"
        elif battery > 20:
            status = "⚠️ OKAY (Flight Safe)"
        else:
            status = "❌ CRITICAL (Charge Immediately)"
            
        print(f"Current Battery: {battery}% | {status}")
        
        # Check every 5 seconds
        time.sleep(5)

except KeyboardInterrupt:
    print("\nMonitor Stopped.")
    tello.end()