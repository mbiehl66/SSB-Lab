"""Strictly causal CNN and CNN-GRU neural VADs.
LayerNorm is applied to channels independently at each frame (never across time).
"""
import torch
from torch import nn
import torch.nn.functional as F

class Block(nn.Module):
    def __init__(self,cin,cout,k,d=1):
        super().__init__();self.left=(k-1)*d
        self.conv=nn.Conv1d(cin,cout,k,dilation=d)
        self.norm=nn.LayerNorm(cout)
    def forward(self,x):
        x=self.conv(F.pad(x,(self.left,0)))
        return F.silu(self.norm(x.transpose(1,2)).transpose(1,2))

class CausalCNN(nn.Module):
    def __init__(self):
        super().__init__()
        self.blocks=nn.Sequential(Block(129,32,5),Block(32,32,3,2),Block(32,32,3,4))
        self.head=nn.Conv1d(32,1,1)
    def forward(self,x):return self.head(self.blocks(x)).squeeze(1)

class CausalCNNGRU(nn.Module):
    def __init__(self):
        super().__init__()
        self.conv=nn.Sequential(Block(129,48,5),Block(48,48,3,2))
        self.gru=nn.GRU(48,64,num_layers=1,batch_first=True)
        self.head=nn.Linear(64,1)
    def forward(self,x):
        z=self.conv(x).transpose(1,2)
        z,_=self.gru(z)
        return self.head(z).squeeze(-1)

ARCH={'cnn':CausalCNN,'cnn_gru':CausalCNNGRU}
