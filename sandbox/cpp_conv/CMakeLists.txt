cmake_minimum_required(VERSION 3.10)
project(convolutionHell)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

file (COPY src/c2.wav DESTINATION ${CMAKE_CURRENT_BINARY_DIR})
file (COPY src/ir.wav DESTINATION ${CMAKE_CURRENT_BINARY_DIR})

# ---------------------------------------------------------
# Header-only library: AudioFile
# ---------------------------------------------------------
add_library(AudioFile INTERFACE)
target_include_directories(AudioFile INTERFACE
    ${CMAKE_CURRENT_SOURCE_DIR}/include
)

# ---------------------------------------------------------
# Static library: FFTConvolver
# ---------------------------------------------------------
set(FFTCONVOLVER_DIR "${CMAKE_CURRENT_SOURCE_DIR}/FFTConvolver")
add_library(FFTConvolver
    "${FFTCONVOLVER_DIR}/FFTConvolver.cpp"
    "${FFTCONVOLVER_DIR}/AudioFFT.cpp"
    "${FFTCONVOLVER_DIR}/TwoStageFFTConvolver.cpp"
    "${FFTCONVOLVER_DIR}/Utilities.cpp"
)

target_include_directories(FFTConvolver PUBLIC
    "${FFTCONVOLVER_DIR}"
)

# Optional: enable SSE optimizations
# target_compile_definitions(FFTConvolver PUBLIC FFTCONVOLVER_USE_SSE)

# ---------------------------------------------------------
# Your executable
# ---------------------------------------------------------
add_executable(convolutionHell src/main.cpp)

target_link_libraries(convolutionHell
    PRIVATE
        AudioFile
        FFTConvolver
)
