"""Desenha dados/nerd-diagrama.svg (as tres dimensoes do NERD). Rode da raiz do repositorio."""
import math
R=200; W=R*math.sqrt(3); S=262; k=1/math.sqrt(3)
C={'p':(0,-S*k),'c':(-S/2,S*k/2),'g':(S/2,S*k/2)}
f=lambda v:f'{v:.1f}'.rstrip('0').rstrip('.')
def hx(cx,cy,r): return ' '.join(f'{f(cx+r*math.sin(math.radians(60*i)))},{f(cy-r*math.cos(math.radians(60*i)))}' for i in range(6))
o=['<svg class="vp-diagrama" viewBox="-310 -357 620 639" role="img" aria-label="Diagrama do NERD: três hexágonos sobrepostos, partidos políticos, comportamento eleitoral e governos, com o NERD na interseção dos três">']
for n in 'cgp': o.append(f'<polygon class="d-hex d-{n}" points="{hx(*C[n],R)}"/>')
# partidos: serie no tempo
o.append('<g class="d-grade">'+''.join(f'<path d="M{f(-x)} {y}H{f(x)}"/>' for y in (-300,-262,-224,-186) for x in [min(W/2,(y+351)*math.sqrt(3))-16])+'</g>')
P=[(-126,-192),(-78,-226),(-28,-262),(20,-212),(68,-240),(114,-268)]
o.append('<path class="d-serie" d="M'+'L'.join(f'{x} {y}' for x,y in P)+'"/>')
o+= [f'<circle class="d-p{i+1}" cx="{x}" cy="{y}" r="11"/>' for i,(x,y) in enumerate(P)]
# comportamento: tres distribuicoes
B=178
for i,(m,s,h) in enumerate([(-206,23,50),(-162,14,82),(-114,19,66)]):
    pts=[(m+s*t/8,B-h*(math.exp(-(t/8)**2/2)-math.exp(-4.5))) for t in range(-24,25)]
    o.append(f'<path class="d-curva d-c{i+1}" d="M'+'L'.join(f'{f(x)} {f(y)}' for x,y in pts)+'"/>')
o.append(f'<path class="d-eixo" d="M-280 {B}H-55"/>')
# governos: rede em estrela
H=(170,146)
N=[(74,96,8,1),(112,82,5,3),(150,88,7,2),(206,84,14,2),(262,100,19,4),(222,132,6,3),(278,158,11,2),(118,130,5,3),(66,152,11,1),(98,194,14,1),(136,178,5,3),(150,224,10,4),(190,214,6,3),(222,190,16,2)]
o.append('<g class="d-elo">'+''.join(f'<path d="M{H[0]} {H[1]}L{x} {y}"/>' for x,y,_,_ in N)+'</g>')
o+=[f'<circle class="d-g{c}" cx="{x}" cy="{y}" r="{r}"/>' for x,y,r,c in N]
o.append(f'<circle class="d-g3" cx="{H[0]}" cy="{H[1]}" r="12"/>')
o.append(f'<polygon class="d-nucleo" points="{hx(0,0,(W-S)/2/math.cos(math.pi/6))}"/>')
o.append('<g class="d-rotulo"><text x="0" y="-132">Partidos</text><text x="0" y="-99">Políticos</text><text x="-178" y="44">Comportamento</text><text x="-178" y="77">Eleitoral</text><text x="176" y="44">Governos</text><text class="d-nerd" x="0" y="8.5">NERD</text></g>')
o.append('</svg>')
open('dados/nerd-diagrama.svg','w').write('\n'.join(o)+'\n')
