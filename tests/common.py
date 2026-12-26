import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for path in (os.path.dirname(HERE), HERE):
    if path not in sys.path:
        sys.path.insert(0, path)

import chess

import render as R
import tracker as T
import vision as A

START = chess.STARTING_FEN
MIDDLE = "r1bq1rk1/pp2bppp/2n1pn2/3p4/2PP4/2N2N2/PP2BPPP/R1BQ1RK1 w - - 0 9"
ENDGAME = "8/5pk1/3Q2p1/4p2p/1r2P2P/6P1/1b3PK1/3R3n w - - 0 1"
PROMOTING = "r3k2r/pPp2ppp/8/4q3/1n1bN3/2P5/P4PPP/R2QKB1R b KQkq - 0 1"


def crop(img, region):
    x, y, side, _ = region
    return A.squares(img[y:y + side, x:x + side])


def learn(img, region):
    sqs = crop(img, region)
    return A.calibrate(region, A.start_side(sqs), sqs)
