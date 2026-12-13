import subprocess
import re
import time
import threading

mac_address = "60:AB:D2:0D:56:E9"

def start_bluetooth_scan():
    """Starts Bluetooth scanning as a separate subprocess."""
    try:
        scan_process = subprocess.Popen(["bluetoothctl", "scan", "on"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return scan_process
    except Exception as e:
        print(f"Error starting Bluetooth scan: {e}")
        return None

def stop_bluetooth_scan(scan_process):
    """Stops the Bluetooth scan by terminating the subprocess."""
    try:
        subprocess.run(["bluetoothctl", "scan", "off"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if scan_process:
            scan_process.terminate()
    except Exception as e:
        print(f"Error stopping Bluetooth scan: {e}")

def get_discovered_devices():
    """Fetches the list of discovered Bluetooth devices."""
    try:
        result = subprocess.run(["bluetoothctl", "devices"], capture_output=True, text=True)
        devices = []
        for line in result.stdout.strip().split("\n"):
            match = re.search(r"Device ([\w:]+) (.+)", line)
            if match:
                mac_address, name = match.groups()
                devices.append((name, mac_address))
        return devices
    except Exception as e:
        print(f"Error fetching discovered devices: {e}")
        return []

def scan_bluetooth_devices(duration=7):
    """Starts scanning for Bluetooth devices asynchronously, waits, then stops."""
    scan_process = start_bluetooth_scan()
    time.sleep(duration)  # Allow time for discovery
    devices = get_discovered_devices()
    stop_bluetooth_scan(scan_process)
    return devices

def is_device_connected(mac_address):
    """Checks if a Bluetooth device is currently connected."""
    try:
        result = subprocess.run(["bluetoothctl", "info", mac_address], capture_output=True, text=True)
        return "Connected: yes" in result.stdout
    except Exception as e:
        print(f"Error checking connection status: {e}")
        return False

def connect_to_device(mac_address):
    """Attempts to connect to a Bluetooth device if not already connected."""
    if is_device_connected(mac_address):
        print(f"Device {mac_address} is already connected.")
        return True
    
    print(f"Attempting to connect to {mac_address}...")
    try:
        result = subprocess.run(["bluetoothctl", "connect", mac_address], capture_output=True, text=True)
        if "Failed" in result.stdout:
            print(f"Failed to connect to {mac_address}.")
            print(result.stdout)
            return False
        print(f"Connected to {mac_address} successfully!")
        print(result.stdout)
        return True
    except Exception as e:
        print(f"Error connecting to {mac_address}: {e}")
        return False

# Example Usage
if __name__ == "__main__":
    print("Checking if device is connected...")
    if is_device_connected(mac_address):
        print(f"✅ Device {mac_address} is connected.")
    else:
        print(f"❌ Device {mac_address} is not connected.")
        success = connect_to_device(mac_address)
        if success:
            print(f"✅ Successfully connected to {mac_address}")
        else:
            print(f"❌ Failed to connect to {mac_address}")

    # print("Scanning for Bluetooth devices...")
    # devices = scan_bluetooth_devices()
    # print("Discovered Bluetooth Devices:")
    # for name, mac in devices:
    #     print(f"{name} - {mac}")

