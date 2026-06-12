from scipy.io import wavfile
import numpy as np

ir = np.zeros(44100//6)
ir[0] = 1

wavfile.write('ident_ir.wav', 44100, ir.astype('float32'))
