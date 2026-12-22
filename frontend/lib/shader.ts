/**
 * The Bloom fragment shader, copied byte for byte from design/reference.html.
 * Do not reformat: the visual tests compare against the reference.
 */
export const FRAGMENT_SHADER = `precision highp float;uniform vec2 R,M;uniform float T,D,Z,O;uniform vec2 C;
mat2 rot(float a){float s=sin(a),c=cos(a);return mat2(c,-s,s,c);}
/* one petal: returns signed inside distance, position along it, position across it */
vec3 petal(vec2 p,float a,float L,float W,float b){p=rot(a)*p;float u=p.y/L;p.x+=b*u*u*L;float k=clamp(u,0.,1.);float w=W*pow(k,.62)*pow(1.-k,.5)*1.75;float d=(w-abs(p.x))*step(0.,u)*step(u,1.)-(1.-step(0.,u)*step(u,1.))*.2;return vec3(d,k,p.x/max(w,.001));}
void main(){vec2 p=(gl_FragCoord.xy-C*R)/(R.y*Z);p.y/=.93;
vec3 bg=mix(vec3(1.),vec3(.09,.231,.176),D);vec3 col=bg;float glow=exp(-dot(p,p)*1.1);col=mix(col,mix(vec3(1.,.86,.915),vec3(.13,.31,.24),D),glow*.75);
for(int i=0;i<13;i++){float f=float(i),ly=i<5?0.:(i<10?1.:2.);float n=ly<2.?5.:3.;float j=ly<1.?f:(ly<2.?f-5.:f-10.);
float br=sin(T*.35+f*1.7)*.035;float a=j*6.28318/n+ly*.63+.31+br+M.x*.07*(ly+1.)*sin(f*2.1);
float L=(ly<1.?1.42:(ly<2.?1.08:.66))*mix(.55,1.,O)*(1.+br*.8);float W=L*(ly<1.?.3:.33)*mix(.5,1.,O);float b=.22*sin(f*2.4+T*.22)+M.y*.05;
vec2 q=p-M*.03*(ly+1.);
vec3 s=petal(q-vec2(.02,-.05),a,L,W,b);col*=1.-.17*smoothstep(-.09,.1,s.x)*mix(1.,.8,D);
vec3 e=petal(q,a,L,W,b);float soft=mix(.012,.003,ly/2.);float cv=smoothstep(0.,soft,e.x);if(cv<=0.)continue;
float u=e.y,v=e.z;
vec3 c=mix(vec3(.86,.2,.45),vec3(1.,.435,.64),smoothstep(0.,.42,u));c=mix(c,vec3(1.,.8,.88),smoothstep(.35,1.05,u)*.9);
float fold=.5+.5*v*sin(a+1.);c=mix(c,vec3(1.,.93,.96),fold*fold*.42);c*=1.-.13*exp(-abs(v)*16.)*(1.-u);
float vn=sin(v*17.+(1.-u)*sign(v)*9.);c*=1.-.045*smoothstep(.72,1.,vn)*(1.-u*.6);
if(D>.5){c=mix(vec3(.07,.2,.15),vec3(.21,.44,.35),smoothstep(0.,1.,u));c+=fold*fold*.07;c*=1.-.1*smoothstep(.72,1.,vn)*(1.-u*.6);c+=vec3(.5,.62,.56)*.22*exp(-e.x*60.);c=mix(c,vec3(1.,.435,.64),.55*exp(-u*u*22.));}else c+=.16*exp(-e.x*42.);
float al=mix(.8,.9,ly/2.)*mix(1.,.62,smoothstep(.45,1.,u));col=mix(col,c,cv*al);}
float r=length(p);col=mix(col,vec3(1.,.93,.8),0.);if(D<.5)col=mix(col,vec3(.66,.12,.34),.5*exp(-r*r*60.));
if(D<.5){vec2 h=gl_FragCoord.xy/R;float tx=exp(-pow(abs((h.x-HX)*R.x/max(R.x*.36,340.)),4.))*smoothstep(H0-.1,H0+.05,h.y);col=mix(col,vec3(1.),tx*.86);col=mix(col,vec3(1.),(1.-smoothstep(0.,.17,h.y))*step(H0,2.));}
else{col=mix(col,bg,.18);}
float g=fract(sin(dot(gl_FragCoord.xy,vec2(12.98,78.23)))*43758.5);gl_FragColor=vec4(col+(g-.5)*.012,1.);}`;

export const VERTEX_SHADER = 'attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}';

/** The reference swaps H0 for a uniform before compiling. */
export const compiledFragmentShader = (): string =>
  FRAGMENT_SHADER.replaceAll('H0', 'HH').replace('uniform vec2 C;', 'uniform vec2 C;uniform float HH,HX;');
