# Sample Discord Bot for Cricket Sensei
# Replace this with your actual bot code

import os
import time
import random

def main():
    print("🏏 Cricket Sensei Bot Starting...")
    print("This is a placeholder bot. Replace with your actual Discord bot code.")

    # Simulate bot activity
    counter = 0
    while True:
        counter += 1
        print(f"[INFO] Bot heartbeat #{counter}")
        if counter % 5 == 0:
            print(f"[DEBUG] Memory check: Simulated OK")
        if counter % 10 == 0:
            print(f"[WARNING] This is a sample warning message")
        if random.random() < 0.05:
            print(f"[ERROR] Simulated error (ignore this)")
        time.sleep(3)

if __name__ == "__main__":
    main()
