import torch
print(torch.__version__)
print(torch.cuda.is_available())      # phải ra True
print(torch.cuda.get_device_name(0))