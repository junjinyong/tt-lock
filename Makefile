# --- Configuration ---
CXX = g++
CXXFLAGS = -std=c++17 -Wall -Wextra -pedantic
LDFLAGS = -L. -ltt_lock
TARGET_LIB = libtt_lock.so
TARGET_EXE = test_program
LIB_SRC = tt_lock.cpp
EXE_SRC = test_main.cpp

.PHONY: all lib exe clean

# --- Main Target ---
all: $(TARGET_LIB) $(TARGET_EXE)
	@echo "Build complete. Run the test program:"
	@echo "export TT_VISIBLE_DEVICES=0,2"
	@echo "LD_LIBRARY_PATH=.:$$LD_LIBRARY_PATH ./$(TARGET_EXE)"

# --- Shared Library Rule ---
$(TARGET_LIB): $(LIB_SRC)
	@echo "Compiling shared library: $^"
	# -fPIC is essential for shared libraries
	# -shared links the object files into a shared object file
	$(CXX) $(CXXFLAGS) -fPIC -shared $^ -o $@

# --- Example Executable Rule ---
$(TARGET_EXE): $(EXE_SRC) $(TARGET_LIB)
	@echo "Compiling and linking executable: $^"
	# Linking against the tt_lock library (-L. -ltt_lock)
	$(CXX) $(CXXFLAGS) $^ $(LDFLAGS) -o $@

# --- Clean Rule ---
clean:
	@echo "Cleaning up build artifacts..."
	rm -f $(TARGET_LIB) $(TARGET_EXE) *.o
