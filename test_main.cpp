#include <iostream>
#include <unistd.h>

// Declare the tt_lock initialization function
extern "C" void tt_lock_init();
extern "C" void tt_lock_cleanup();

int main() {
    // Initialize tt_lock (acquires device locks)
    tt_lock_init();
    std::cout << "\n[TEST PROGRAM] Main function started." << std::endl;
    std::cout << "[TEST PROGRAM] This output means the tt_lock pre-execution logic succeeded." << std::endl;
    
    // Simulate work being done
    std::cout << "[TEST PROGRAM] Working for a few seconds..." << std::endl;
    sleep(60);
    
    std::cout << "[TEST PROGRAM] Main function finished." << std::endl;
    
    // Clean up and release locks
    tt_lock_cleanup();
    return 0;
}
