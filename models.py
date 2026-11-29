def p(v,a,b): return dict(value=v,min=a,max=b)
def c(label,lhs,rhs,scale=1): return dict(label=label,lhs=lhs,rhs=rhs,op='<=',scale=scale)
MODELS={
 'Low-voltage resistor (ideal DC)':dict(parameters={'V':p(3,0,5),'R':p(100,50,200)},equations={'I':'V/R','P':'V**2/R'},constraints=[c('Current','I','0.04',.04),c('Power','P','0.25',.25)]),
 'Insulated box (steady state)':dict(parameters={'Q':p(10,0,30),'Rth':p(2,0.5,4),'Ta':p(20,20,20)},equations={'T':'Ta+Q*Rth'},constraints=[c('Temperature','T','60',40)]),
 'Ideal spring (Hooke law)':dict(parameters={'F':p(4,0,10),'k':p(100,50,200)},equations={'x':'F/k','U':'0.5*k*x**2'},constraints=[c('Displacement','x','0.05',.05),c('Energy','U','0.3',.3)]),
 'Custom example':dict(parameters={'x':p(1,-3,3),'y':p(1,-3,3)},equations={'radius_squared':'x**2+y**2'},constraints=[c('Radius','radius_squared','4',4)])}
MODELS['Gravity-fed tank (ideal orifice)']=dict(parameters={'h':p(0.5,0.01,2),'A':p(.001,.0001,.003),'g':p(9.81,9.81,9.81)},equations={'flow':'A*sqrt(2*g*h)'},constraints=[dict(label='Minimum flow',lhs='flow',rhs='0.002',op='>=',scale=.002)])
MODELS['Mixing two water streams (ideal)']=dict(parameters={'m1':p(1,.1,3),'m2':p(1,.1,3),'T1':p(20,20,20),'T2':p(60,60,60)},equations={'T':'(m1*T1+m2*T2)/(m1+m2)'},constraints=[c('Upper temperature','T','45',25),dict(label='Lower temperature',lhs='T',rhs='35',op='>=',scale=25)])

# Temperature variables in these two models are differences from the same reference
# (273.15 K), not absolute temperatures; the affine offset cancels in these equations.
_UNIT_METADATA={
 'Low-voltage resistor (ideal DC)':({'V':'V','R':'ohm'},['A','W']),
 'Insulated box (steady state)':({'Q':'W','Rth':'K/W','Ta':'K'},['K']),
 'Ideal spring (Hooke law)':({'F':'N','k':'N/m'},['m','J']),
 'Custom example':({'x':'1','y':'1'},['1']),
 'Gravity-fed tank (ideal orifice)':({'h':'m','A':'m**2','g':'m/s**2'},['m**3/s']),
 'Mixing two water streams (ideal)':({'m1':'kg/s','m2':'kg/s','T1':'K','T2':'K'},['K','K']),
}
for name,(units,limits) in _UNIT_METADATA.items():
    for k,u in units.items(): MODELS[name]['parameters'][k]['unit']=u
    for constraint,u in zip(MODELS[name]['constraints'],limits): constraint['rhs_unit']=u
for name in ('Insulated box (steady state)','Mixing two water streams (ideal)'):
    MODELS[name]['notes']='Temperatures are offsets in kelvins from 273.15 K (numerically degrees Celsius). Only this common-reference linear model is valid.'
MODELS['RC charging (ideal DC)']=dict(parameters={'V':dict(p(3,1,5),unit='V'),'R':dict(p(1000,500,2000),unit='ohm'),'C':dict(p(.001,.0005,.002),unit='F'),'t':dict(p(1,.1,4),unit='s')},equations={'tau':'R*C','Vc':'V*(1-exp(-t/tau))'},constraints=[dict(c('Maximum capacitor voltage','Vc','4',4),rhs_unit='V'),dict(label='Minimum capacitor voltage',lhs='Vc',rhs='1',rhs_unit='V',op='>=',scale=1)])
MODELS['Rectangular garden area']=dict(parameters={'length':dict(p(2,1,5),unit='m'),'width':dict(p(2,1,5),unit='m')},equations={'area':'length*width','perimeter':'2*(length+width)'},constraints=[dict(label='Minimum area',lhs='area',rhs='4',rhs_unit='m**2',op='>=',scale=4),dict(c('Maximum perimeter','perimeter','12',12),rhs_unit='m')])
