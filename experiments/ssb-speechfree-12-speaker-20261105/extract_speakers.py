import tarfile,pathlib,argparse
chapters={'2277':'149896','2035':'147960','2086':'149214','7976':'110124','1988':'147956','777':'126732','1673':'143396','8297':'275156','5536':'43358','6345':'93302','6295':'244435','6313':'66125'}
parser=argparse.ArgumentParser();parser.add_argument('--tar',default='/mnt/data/dev-clean.tar.gz');parser.add_argument('--out',default=str(pathlib.Path(__file__).parent/'source'));args=parser.parse_args()
root=pathlib.Path(args.out)
with tarfile.open(args.tar,'r:gz') as archive:
 n=0
 for info in archive:
  p=pathlib.PurePosixPath(info.name);bits=p.parts
  if len(bits)==5 and bits[0:2]==('LibriSpeech','dev-clean') and chapters.get(bits[2])==bits[3] and info.isfile() and (p.suffix in ('.flac','.txt')):
   dest=root/pathlib.Path(*bits[2:]);dest.parent.mkdir(parents=True,exist_ok=True)
   with archive.extractfile(info) as a,dest.open('wb') as b:
    while block:=a.read(1048576):b.write(block)
   n+=1
print('extracted',n,'files, chapters',len(chapters))
