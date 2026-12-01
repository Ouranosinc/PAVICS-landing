# NBVAL_SKIP
# from dask.distributed import WorkerPlugin
# import ctypes
# import sys

# def _silence_hdf5_c():
#     # Find loaded libhdf5 in the current worker process
#     for libname in ("libhdf5.so", "libhdf5.dylib", "hdf5.dll"):
#         try:
#             lib = ctypes.CDLL(libname)
#             # H5Eset_auto2(H5E_DEFAULT=0, func=None, client_data=None)
#             lib.H5Eset_auto2(ctypes.c_int64(0), None, None)
#             return
#         except OSError:
#             continue
#     # Fallback via h5py if available
#     try:
#         import h5py
#         h5py._errors.silence_errors()
#     except Exception:
#         pass

# class SilenceHDF5Plugin(WorkerPlugin):
#     def setup(self, worker):
#         # Silence main worker thread
#         _silence_hdf5_c()
#         # Silence every new thread spawned by Dask's ThreadPoolExecutor
#         def thread_hook(frame, event, arg):
#             if event == "call":
#                 _silence_hdf5_c()
#                 sys.setprofile(None)  # Only needs to run once per thread
#         sys.setprofile(thread_hook)
#         import threading
#         threading.setprofile(thread_hook)

import ctypes
import ctypes.util
import sys
import threading
from dask.distributed import WorkerPlugin


def _silence_hdf5_c() -> None:
    """Disable automatic HDF5 C-library error printing to stderr for the current thread."""
    # Common library names plus dynamic system lookup (covers Linux, macOS, Windows, and Conda)
    candidates = [
        "libhdf5.so",
        "libhdf5.dylib",
        "hdf5.dll",
        ctypes.util.find_library("hdf5"),
    ]

    for libname in filter(None, candidates):
        try:
            lib = ctypes.CDLL(libname)
            # Explicitly define C types to prevent integer/pointer truncation across platforms
            # herr_t H5Eset_auto2(hid_t estack_id, H5E_auto2_t func, void *client_data)
            lib.H5Eset_auto2.argtypes = [ctypes.c_int64, ctypes.c_void_p, ctypes.c_void_p]
            lib.H5Eset_auto2.restype = ctypes.c_int

            # H5E_DEFAULT = 0, func = None, client_data = None
            lib.H5Eset_auto2(0, None, None)
            return
        except (OSError, AttributeError):
            continue

    # Fallback via h5py if installed and libhdf5 wasn't found by name (e.g., bundled wheels)
    try:
        import h5py
        h5py._errors.silence_errors()
    except Exception:
        pass


class SilenceHDF5Plugin(WorkerPlugin):
    """Dask WorkerPlugin to suppress benign HDF5-DIAG C-library stderr spam across worker threads."""

    def setup(self, worker) -> None:
        # Silence the main worker thread immediately
        _silence_hdf5_c()

        def thread_hook(frame, event, arg):
            if event == "call":
                _silence_hdf5_c()
                # Clear the profile hook for this specific thread once run to avoid overhead
                sys.setprofile(None)

        # Apply to the current thread and any future threads spawned by Dask's ThreadPoolExecutor
        sys.setprofile(thread_hook)
        threading.setprofile(thread_hook)

    def teardown(self, worker) -> None:
        # Clean up profiling hooks when the worker shuts down
        sys.setprofile(None)
        threading.setprofile(None)