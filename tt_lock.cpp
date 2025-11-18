#include <iostream>
#include <fstream>
#include <string>
#include <sstream>
#include <vector>
#include <set>
#include <unistd.h>     // For getpid(), sleep(), access()
#include <fcntl.h>      // For open(), fcntl() or flock()
#include <sys/file.h>   // For flock()
#include <cstdlib>      // For getenv(), system()
#include <ctime>        // For time()
#include <glob.h>       // For glob()
#include <pwd.h>        // For getpwuid()
#include <csignal>      // For signal handling

// --- Constants ---
const std::string LOCK_DIR = "/tmp";
const std::set<int> DEVICE_IDS = {0, 1, 2, 3};
const int LOCK_WAIT_SECONDS = 5;
const std::string RESET_COMMAND = "tt-smi -r";

// Struct to hold lock info and file descriptor
struct DeviceLock {
    int device_id = -1;
    int fd = -1; // File descriptor
    std::string path;
};

std::vector<DeviceLock> acquired_locks;

// Function Prototypes
void release_locks();
void perform_reset(const std::set<int>& devices);
std::vector<std::string> glob_pattern(const std::string& pattern);
std::string get_username();
void signal_handler(int signum);

// Signal handler for cleanup
void signal_handler(int signum) {
    std::cerr << "\nReceived signal " << signum << ". Cleaning up locks..." << std::endl;
    release_locks();
    exit(1);
}

// --- Core Lock Class (RAII for automatic release) ---
class TTLockGuard {
public:
    TTLockGuard() {
        // Setup signal handlers for clean shutdown
        signal(SIGTERM, signal_handler);
        signal(SIGINT, signal_handler);
        
        // 1. Check/Validate TT_VISIBLE_DEVICES
        std::set<int> devices_to_lock;
        try {
            devices_to_lock = check_tt_visible_devices();
        } catch (const std::runtime_error& e) {
            std::cerr << "Error: " << e.what() << std::endl;
            exit(1);
        }

        // 2. Check for TT_RESET=1 and perform conditional reset
        if (getenv("TT_RESET") && std::string(getenv("TT_RESET")) == "1") {
            std::cout << "TT_RESET=1 detected. Waiting for all locks (0-3) to be free for reset..." << std::endl;
            
            // Wait for all devices to be free before reset
            bool all_free = false;
            while (!all_free) {
                all_free = true;
                for (int device_id : DEVICE_IDS) {
                    std::string pattern = LOCK_DIR + "/tt_lock_" + std::to_string(device_id) + "_*.lock";
                    std::vector<std::string> existing_locks = glob_pattern(pattern);
                    if (!existing_locks.empty()) {
                        all_free = false;
                        break;
                    }
                }
                
                if (!all_free) {
                    std::cout << "Waiting for all devices to be free for reset..." << std::endl;
                    sleep(LOCK_WAIT_SECONDS);
                }
            }
            
            perform_reset(DEVICE_IDS);
        }

        // 3. Acquire Locks
        for (int id : devices_to_lock) {
            acquire_lock(id);
        }
    }

    ~TTLockGuard() {
        // 5. Release Locks (automatically called on exit)
        release_locks();
    }

private:
    std::set<int> check_tt_visible_devices() {
        const char* devices_env = getenv("TT_VISIBLE_DEVICES");
        if (!devices_env) {
            throw std::runtime_error("TT_VISIBLE_DEVICES environment variable is NOT set.");
        }
        
        std::set<int> requested_devices;
        std::string devices_str(devices_env);
        std::stringstream ss(devices_str);
        std::string token;
        
        while (std::getline(ss, token, ',')) {
            // Trim whitespace
            token.erase(0, token.find_first_not_of(" \t\n\r"));
            token.erase(token.find_last_not_of(" \t\n\r") + 1);
            
            if (token.empty()) continue;
            
            try {
                int device_id = std::stoi(token);
                if (DEVICE_IDS.find(device_id) == DEVICE_IDS.end()) {
                    throw std::runtime_error("Invalid device ID: " + token + ". Must be among {0, 1, 2, 3}.");
                }
                requested_devices.insert(device_id);
            } catch (const std::invalid_argument&) {
                throw std::runtime_error("TT_VISIBLE_DEVICES must contain comma-separated integers.");
            }
        }
        
        if (requested_devices.empty()) {
            throw std::runtime_error("TT_VISIBLE_DEVICES is empty or invalid.");
        }
        
        return requested_devices;
    }

    void acquire_lock(int device_id) {
        std::string lock_pattern = LOCK_DIR + "/tt_lock_" + std::to_string(device_id) + "_*.lock";
        std::string lock_path = LOCK_DIR + "/tt_lock_" + std::to_string(device_id) + "_" + std::to_string(getpid()) + ".lock";

        // Wait loop to check if any lock file for this device exists
        while (true) {
            std::vector<std::string> existing_locks = glob_pattern(lock_pattern);
            if (existing_locks.empty()) {
                break;
            }
            std::cout << "Waiting for lock on device " << device_id << "..." << std::endl;
            sleep(LOCK_WAIT_SECONDS);
        }
        
        // Create and open lock file
        int fd = open(lock_path.c_str(), O_CREAT | O_WRONLY | O_EXCL, 0666);
        if (fd == -1) {
            // Race condition: another process created the file
            acquire_lock(device_id); // Retry
            return;
        }

        // Write PID, timestamp, user to file
        std::string content = std::to_string(getpid()) + "," + 
                             std::to_string(time(NULL)) + "," + 
                             get_username();
        if (write(fd, content.c_str(), content.length()) == -1) {
            close(fd);
            unlink(lock_path.c_str());
            throw std::runtime_error("Could not write to lock file.");
        }

        // Attempt to acquire exclusive, non-blocking lock
        if (flock(fd, LOCK_EX | LOCK_NB) == -1) {
            // Handle race condition: remove file and retry
            close(fd);
            unlink(lock_path.c_str());
            acquire_lock(device_id); // Retry
            return;
        }
        
        acquired_locks.push_back({device_id, fd, lock_path});
        std::cout << "Successfully acquired lock on device " << device_id << "." << std::endl;
    }
};

// For explicit initialization - user must call tt_lock_init() at the start of main()
static TTLockGuard* global_lock_guard = nullptr;

extern "C" {
    void tt_lock_init() {
        if (!global_lock_guard) {
            global_lock_guard = new TTLockGuard();
        }
    }
    
    void tt_lock_cleanup() {
        if (global_lock_guard) {
            delete global_lock_guard;
            global_lock_guard = nullptr;
        }
    }
} 

// Implementation of helper functions
void release_locks() {
    for (auto& lock : acquired_locks) {
        if (lock.fd != -1) {
            close(lock.fd); // This releases the lock
            unlink(lock.path.c_str()); // Remove the file
            std::cout << "Released lock on device " << lock.device_id << std::endl;
        }
    }
    acquired_locks.clear();
}

void perform_reset(const std::set<int>& devices) {
    std::cout << "--- Performing device reset using: " << RESET_COMMAND << " ---" << std::endl;
    int result = system(RESET_COMMAND.c_str());
    if (result == 0) {
        std::cout << "--- Reset complete. ---" << std::endl;
    } else {
        std::cerr << "Warning: Reset command exited with code " << result << std::endl;
    }
}

// Helper function to perform glob pattern matching
std::vector<std::string> glob_pattern(const std::string& pattern) {
    std::vector<std::string> results;
    glob_t glob_result;
    
    if (glob(pattern.c_str(), GLOB_TILDE, NULL, &glob_result) == 0) {
        for (size_t i = 0; i < glob_result.gl_pathc; ++i) {
            results.push_back(std::string(glob_result.gl_pathv[i]));
        }
    }
    
    globfree(&glob_result);
    return results;
}

// Helper function to get the current username
std::string get_username() {
    const char* user = getenv("USER");
    if (user) {
        return std::string(user);
    }
    
    // Fallback to getpwuid if USER env var is not set
    struct passwd* pw = getpwuid(getuid());
    if (pw) {
        return std::string(pw->pw_name);
    }
    
    return "unknown";
}
