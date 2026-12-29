// Sahara - by Patrice Terrier / objreader (https://www.shadertoy.com/view/7clBDS)
// License: CC BY-NC-SA 4.0 - https://creativecommons.org/licenses/by-nc-sa/4.0/
// Adapted for fullscreen background use: mouse parallax, live walk/mist/galaxy options.
export default `// SAHARA | Image | by Patrice Terrier (objreader)
// Music: "Golden Dunes Meditation" by Djovan (Pixabay), loop of 73 seconds
// No input channel: the music levels are stored in MU, so the picture follows the Sound tab
#define ZERO int(min(iTime, 0.0))    // always 0, but the compiler cannot know it: loops stay loops, fast to compile

// curves: 8 points each, picture pixels
const vec2 P[104] = vec2[104](
// 0 foreground left
vec2(-300,1110),vec2(0,1026),vec2(300,945),vec2(500,884),vec2(822,795),vec2(930,768),vec2(1005,755),vec2(1060,757),
// 1 foreground right
vec2(960,744),vec2(1010,752),vec2(1036,760),vec2(1111,786),vec2(1278,838),vec2(1500,898),vec2(1792,975),vec2(2000,1030),
// 2 foreground crest x(y)
vec2(740,1026),vec2(765,1037),vec2(797,1033),vec2(858,1005),vec2(913,944),vec2(969,878),vec2(1024,811),vec2(1100,720),
// 3 left hero front
vec2(-200,880),vec2(0,832),vec2(350,747),vec2(474,712),vec2(511,707),vec2(556,729),vec2(662,757),vec2(722,800),
// 4 left hero back
vec2(-200,842),vec2(0,800),vec2(200,757),vec2(350,720),vec2(480,680),vec2(540,658),vec2(562,653),vec2(600,653),
// 5 its crest x(y)
vec2(640,550),vec2(654,559),vec2(668,567),vec2(682,570),vec2(692,565),vec2(698,545),vec2(704,515),vec2(712,500),
// 6 valley
vec2(500,668),vec2(561,656),vec2(650,669),vec2(725,687),vec2(790,700),vec2(850,704),vec2(900,703),vec2(1000,700),
// 7 bowl
vec2(500,712),vec2(610,730),vec2(700,729),vec2(800,719),vec2(900,702),vec2(1000,682),vec2(1075,661),vec2(1122,646),
// 8 lit band
vec2(480,690),vec2(520,706),vec2(600,728),vec2(700,757),vec2(750,772),vec2(822,795),vec2(900,822),vec2(1000,860),
// 9 slip face right edge x(y)
vec2(640,1112),vec2(660,1135),vec2(674,1157),vec2(692,1167),vec2(715,1162),vec2(735,1145),vec2(752,1112),vec2(762,1040),
// 10 right hero
vec2(1060,640),vec2(1122,646),vec2(1200,671),vec2(1245,690),vec2(1400,741),vec2(1600,768),vec2(1792,796),vec2(2000,830),
// 11 centre dunes
vec2(560,694),vec2(690,676),vec2(800,650),vec2(850,671),vec2(915,675),vec2(970,643),vec2(1030,664),vec2(1140,668),
// 12 left back dune
vec2(-200,722),vec2(0,703),vec2(170,674),vec2(300,637),vec2(335,627),vec2(400,644),vec2(480,656),vec2(600,664)
);
const uint MU[365] = uint[365](
1647777828u,925184541u,521676055u,286272786u,1077462287u,606443276u,592742665u,340823560u,188050184u,119820300u,505235728u,288519475u,
153835562u,523923239u,289297459u,153703231u,85999167u,422462013u,236925488u,169617450u,154411304u,88483881u,53620779u,36252201u,
237779745u,120600354u,86649132u,54338863u,20456752u,19209773u,35397673u,34939697u,18359847u,539538244u,303798842u,305004343u,
1088274220u,613721891u,1032908572u,1335164695u,744734487u,1582694171u,894615330u,541692196u,408317223u,227184939u,257781054u,406737457u,
221658421u,120467003u,69607995u,53615175u,423175245u,238232640u,137504321u,70331970u,338636351u,187117630u,103623490u,70788668u,
69607734u,53029424u,36446009u,53548853u,69607468u,86646311u,87367212u,71440937u,70000174u,69935917u,573315892u,321462835u,
1304830505u,730077992u,408492588u,221977129u,120001322u,627642913u,675697470u,882763654u,497200766u,1705091194u,963424098u,860393294u,
595197759u,324124466u,322342952u,220884000u,589192191u,320497868u,220682915u,706370690u,404187249u,354897524u,271729255u,2100268031u,
1178167756u,1244221091u,976763778u,657992808u,892873811u,891627084u,1311910216u,809508934u,977192512u,808358980u,757035007u,423711948u,
455819171u,556609410u,304247656u,757421651u,807121731u,1821360759u,1150141023u,2338258785u,1330305357u,1166920510u,711432241u,392025896u,
2221528120u,1246142253u,709064496u,529373517u,2071950335u,1163227391u,658068684u,371873981u,271082919u,1009142937u,606484886u,724777180u,
405220530u,925442702u,522727026u,354756955u,371205705u,286990907u,2456493368u,1380457014u,774911531u,438315048u,2938604031u,1663068119u,
941706668u,522795658u,370916974u,1008373592u,572418886u,807424096u,952622669u,2175205181u,1215291697u,3489652775u,1974970399u,1115412761u,
4127194144u,2326462241u,1317136154u,748858901u,3446525672u,1956289491u,1097299120u,628194189u,882553208u,1386448251u,778920828u,457788351u,
255213977u,1110260602u,623586664u,354493034u,204945513u,405223264u,4272433495u,2406491223u,1372089934u,782259012u,2289401452u,1297702654u,
725370827u,407057826u,573877122u,690192488u,745118803u,1426055096u,2952789907u,1658047094u,2617245534u,1470889803u,829670460u,3086979888u,
3132539689u,1770958630u,1351601957u,947822375u,1634760485u,1098344411u,743463855u,641815180u,1379762032u,774856546u,438585178u,2203948498u,
1247703208u,692016263u,1076772716u,859385686u,2473843525u,1884136532u,1498009923u,842112314u,2171066940u,1229300798u,724466482u,1180020553u,
658015290u,944337967u,809984551u,456083759u,1076449062u,4294967074u,3299524381u,1975310871u,2952789780u,1659420434u,2466163985u,1386906126u,
4294951445u,3120534033u,2796187150u,1585295116u,895910665u,4288259071u,2423487195u,1364352176u,1548862092u,4286681456u,2421583194u,1362776648u,
757555455u,439109836u,3444061859u,1932539522u,1093564815u,606362495u,4294919284u,2427073373u,1366435402u,776754625u,691230618u,3745180415u,
2116857804u,1194689699u,1697251213u,3191848827u,1798344802u,3033164879u,3607069695u,4294955212u,3925856419u,2209463170u,2295512168u,3989815891u,
4274229571u,2901177141u,1973344555u,1315620386u,3874661147u,2831718911u,2242082255u,1332567206u,2456053381u,1382604408u,978298720u,775322957u,
3427137535u,1932442060u,1092586403u,606301570u,2871831656u,1612611965u,909147519u,2560654181u,1449895249u,1548450945u,877747559u,1163219953u,
658063041u,405155738u,521741180u,287339363u,2217104975u,2237564479u,2759967964u,1991821744u,3870031757u,2188623729u,1229819994u,1824549960u,
1506261562u,4291095086u,2424549413u,3000534045u,1922720535u,3313478372u,1867874231u,1062822546u,591109237u,1464074077u,4283154251u,2419232828u,
1361210587u,758403503u,4248912524u,2401973616u,1344094298u,756374349u,907363408u,4286722880u,2421658419u,1583837134u,2219864997u,2237755012u,
1265193680u,712064679u,676081285u,2068945771u,1514960213u,1096785732u,2646463945u,1840423079u,1084913798u,1589837419u,2057751894u,1349491268u,
3266740279u,3167615020u,1787410979u,1331465244u,927426838u,576082194u,1819035391u,1028338892u,1028933795u,624464258u,2721410408u,1529041491u,
1613259587u,908544767u,505755852u,4282854563u,2419017602u,1362183040u,1546678897u,4289222245u,2423278417u,1363884110u,759704443u,758129515u,
4290325342u,4286324825u,3327334471u,3732607545u,2907836973u);
vec4 mu(int i){ uint v = MU[i % 365]; return vec4(v & 255u, (v >> 8) & 255u, (v >> 16) & 255u, v >> 24)/255.0; }
// bass, low, middle, high at time t (loop of 73 s)
vec4 music(float t){ float x = t*5.0; int i = int(x); return mix(mu(i), mu(i + 1), fract(x)); }
vec4 M; float T0, ADV; vec2 CAM, SW;
// a layer comes closer around the vanishing point, z = its depth, and answers to the step
vec2 near(vec2 p, float z){ return vec2(850,604) + (p - vec2(850,604))/(1.0 + ADV*z) + (SW + uMouse*uParallax)*z; }
float h1(float n){ return fract(sin(n*12.9898)*43758.5453); }
float h2(vec2 p){ vec3 q = fract(vec3(p.xyx)*0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y)*q.z); }
float ns(vec2 p){ vec2 i = floor(p), f = p - i; f = f*f*(3.0 - 2.0*f);
 vec4 X = fract(vec4(i.x, i.x + 1.0, i.x, i.x + 1.0)*0.1031), Y = fract(vec4(i.y, i.y, i.y + 1.0, i.y + 1.0)*0.1031);
 vec4 k = X*(Y + 33.33) + Y*(X + 33.33) + X*(X + 33.33), h = fract(((X + k) + (Y + k))*(X + k));
 return mix(mix(h.x, h.y, f.x), mix(h.z, h.w, f.x), f.y); }
float fb(vec2 p){ float s = 0.0156, a = 0.5; for (int i = ZERO; i < 4; i++){ s += a*ns(p); p = mat2(1.6,1.2,-1.2,1.6)*p + 7.3; a *= 0.5; } return s; }
// value and slope of curve c at x
vec2 S(int c, float x){
 int k = c*8, i = 0;
 for (int j = 1; j < 7; j++) if (x > P[k + j].x) i = j;
 vec2 a = P[k + i], b = P[k + i + 1], z = P[k + max(i - 1, 0)], e = P[k + min(i + 2, 7)];
 float w = b.x - a.x, t = clamp((x - a.x)/w, 0.0, 1.0), m0 = (b.y - z.y)/(b.x - z.x)*w, m1 = (e.y - a.y)/(e.x - a.x)*w, d = a.y - b.y;
 float A = 2.0*d + m0 + m1, B = -3.0*d - 2.0*m0 - m1;
 return vec2(((A*t + B)*t + m0)*t + a.y, ((3.0*A*t + 2.0*B)*t + m0)/w);
}
// signed distance below / left of a curve
// all the curves are read once per pixel, in one loop: quick to compile. Plain variables, no working table:
// a table would go to the slow memory of the graphics card
vec2 SV0, SV1, SV2, SV3, SV4, SV5, SV6, SV7, SV8, SV9, SV10, SV11, SV12, SV13, PL0, PL1, PL2;
float D(vec2 s, vec2 p){ return (p.y - s.x)/sqrt(1.0 + s.y*s.y); }
vec3 warm(float v){
 vec3 c = mix(vec3(18,20,33), vec3(74,66,72), smoothstep(0.0,0.3,v));
 c = mix(c, vec3(160,122,102), smoothstep(0.25,0.55,v));
 c = mix(c, vec3(238,192,138), smoothstep(0.5,0.85,v));
 return mix(c, vec3(255,238,196), smoothstep(0.85,1.2,v))/255.0; }
vec3 cold(float v){
 vec3 c = mix(vec3(7,8,18), vec3(15,34,54), smoothstep(0.0,0.3,v));
 c = mix(c, vec3(44,78,97), smoothstep(0.25,0.6,v));
 return mix(c, vec3(150,160,160), smoothstep(0.6,1.1,v))/255.0; }
vec3 sand(float v, float w){ return mix(cold(v), warm(v), clamp(w,0.0,1.0)); }
float G(vec2 d){ return exp(-dot(d,d)); }

const vec4 B[17] = vec4[17]( // gas: x, y, long, short  (along the band)
vec4(300,95,190,62), vec4(430,185,95,34), vec4(610,60,210,60), vec4(655,280,60,38), vec4(890,300,150,80),
vec4(1010,380,90,75), vec4(1385,440,75,34), vec4(1180,330,85,50), vec4(800,410,240,130), vec4(740,350,70,30),
vec4(850,450,62,34), vec4(925,495,70,34), vec4(890,360,50,45), vec4(1010,455,62,34), vec4(530,185,60,30), vec4(850,460,170,70), vec4(600,115,70,28));
const vec4 C[17] = vec4[17]( // colour
vec4(34,76,86,1), vec4(48,84,88,1), vec4(40,74,84,1), vec4(170,178,165,1), vec4(62,112,112,1),
vec4(30,104,120,1), vec4(16,66,84,0), vec4(6,46,62,0), vec4(4,42,60,0), vec4(92,100,102,1),
vec4(182,142,104,1), vec4(146,108,82,1), vec4(120,92,84,1), vec4(120,92,92,1), vec4(48,66,74,1), vec4(48,58,58,0), vec4(36,48,54,1));
const vec3 T[26] = vec3[26]( // stars of the picture
vec3(140,381,1.),vec3(342,175,1.),vec3(346,202,.8),vec3(666,18,.8),vec3(1081,75,.8),vec3(1142,128,.9),vec3(1257,247,.9),
vec3(1152,272,.8),vec3(1087,354,1.1),vec3(1294,362,1.),vec3(1401,277,.8),vec3(1431,397,1.4),vec3(1588,293,.8),vec3(1574,324,1.),
vec3(1615,445,.7),vec3(1525,522,.7),vec3(1691,518,.6),vec3(1571,174,.5),vec3(1530,66,.45),vec3(1521,200,.4),vec3(1314,275,.4),
vec3(1332,257,.35),vec3(1414,300,.35),vec3(1560,154,.4),vec3(908,496,.9),vec3(1570,271,.35));

vec3 sky(vec2 p, float px){
 vec2 p0 = p; p += CAM*vec2(-26.0,-9.0);           // the sky slides the other way
 float ph = T0*6.2831853/73.0; vec2 fl = 0.22*vec2(cos(ph) - 1.0, sin(ph));
 vec2 q = p/1024.0;
 // night
 vec3 c = mix(vec3(10,9,23), vec3(7,46,74), G((p - vec2(770,300))/vec2(560,330)))/255.0;
 c += vec3(4,24,32)/255.0*G((p - vec2(1290,450))/vec2(400,190)) + vec3(5,30,38)/255.0*G((p - vec2(735,395))/vec2(230,120));
 vec2 ws = vec2(ns(q*4.0 + 3.0 + fl), ns(q*4.0 + 19.0 - fl)) - 0.5;
 vec2 fc0, fc1, fc2, fc3, fc4; fc0 = q*5.0 + 3.0 + fl; fc1 = q*5.0 + 19.0 - fl; fc2 = q*9.0 + ws*1.6; fc3 = q*21.0 + ws*1.4; fc4 = q*13.0 + ws*1.2 + 31.0;
 float fs0 = 0.0, fs1 = 0.0, fs2 = 0.0, fs3 = 0.0, fs4 = 0.0; for (int i = ZERO; i < 5; i++) { float x = fb(i == 0 ? fc0 : i == 1 ? fc1 : i == 2 ? fc2 : i == 3 ? fc3 : fc4); fs0 = i == 0 ? x : fs0; fs1 = i == 1 ? x : fs1; fs2 = i == 2 ? x : fs2; fs3 = i == 3 ? x : fs3; fs4 = i == 4 ? x : fs4; }
 vec2 w = vec2(fs0, fs1) - 0.48;
 float f = fs2, f2 = fs3;
 vec2 pw = p + w*150.0 + (f2 - 0.48)*38.0;
 vec3 g = vec3(0);
 for (int i = ZERO; i < 17; i++){
  vec2 d = mix(p + w*40.0, pw, C[i].w) - B[i].xy;
  d = vec2(d.x*0.80 + d.y*0.60, -d.x*0.60 + d.y*0.80)/B[i].zw;
  float a = exp(-dot(d,d)); g += C[i].rgb*a; }
 float bl = fs4; bl = 1.0 - sqrt(pow(2.0*bl - 1.0, 2.0) + 0.012)*2.0;
 float tex = mix(1.0, smoothstep(0.25,0.70,f)*1.6, 0.72)*mix(1.0, f2*2.05, 0.60)*(0.62 + 0.55*bl);
 g = mix(vec3(dot(g, vec3(0.3,0.5,0.2))), g, 0.86);
 c += uGalaxy*g/255.0*tex*(0.47 + 0.18*M.z);
 // the core turns to cream, highlights roll off
 float co = G(vec2(dot(p + w*110.0 - vec2(862,458), vec2(0.80,0.60))/105.0, dot(p + w*110.0 - vec2(862,458), vec2(-0.60,0.80))/40.0));
 float lu = dot(c, vec3(0.3,0.5,0.2)); c = mix(c, vec3(1.10,0.98,0.84)*lu*0.98, clamp(co*1.15,0.0,0.92)*smoothstep(0.15,0.5,lu));
 co = G((p + w*90.0 - vec2(655,280))/vec2(48,40)); c = mix(c, vec3(1.0,0.98,0.90)*lu*1.08, 0.6*co);
 c = mix(c, 0.62 + 0.36*(1.0 - exp(-(c - 0.62)/0.36)), step(0.62, c));
 // dark dust
 float along = dot(p - vec2(850,440), vec2(0.80,0.60)), ac = dot(p - vec2(850,440), vec2(-0.60,0.80));
 float lane = exp(-pow((ac + 52.0 + (f - 0.48)*190.0 + along*0.05)/27.0, 2.0))*smoothstep(-560.0,-380.0,along)*(1.0 - smoothstep(150.0,260.0,along));
 lane = max(lane*0.75, 0.9*G((pw - vec2(965,470))/vec2(62,34)));
 lane = max(lane, 0.8*G((pw - vec2(925,385))/vec2(24,48)));
 lane = max(lane, 0.75*G((vec2(pw.x*0.80 + pw.y*0.60, -pw.x*0.60 + pw.y*0.80) - vec2(480,-60))/vec2(130,26)));
 c = mix(c, vec3(8,30,56)/255.0, lane*smoothstep(0.30,0.55,f2 + 0.10));
 // star dust
 float lum = dot(c, vec3(0.33)), cl = smoothstep(0.42,0.66, ns(p/38.0 + 40.0))*smoothstep(0.02,0.30,lum); vec3 sc = vec3(0);
 for (int i = ZERO; i < 4; i++){
  float r = i == 0 ? 3.4*max(px,1.0) : i == 1 ? 5.3*max(px,1.0) : i == 2 ? 15.0 : 31.0;
  float an = 0.37 + float(i)*0.83; vec2 u = mat2(cos(an),sin(an),-sin(an),cos(an))*p/r + float(i)*17.3; u.x += 13.0*h1(floor(u.y) + float(i)*5.0); vec2 id = floor(u); float h = h2(id + 0.5);
  float th = i == 0 ? 0.40 : i == 1 ? 0.93 - 0.17*cl : i == 2 ? 0.90 - 0.24*cl : 0.82;
  if (h <= th) continue;                             // most cells are empty
  vec2 o = vec2(h2(id + 11.1), h2(id + 47.7))*0.7 + 0.15;
  float R = max(i < 2 ? 0.75 : i == 2 ? 0.95 : 1.25, 0.62*px), am = (h - th)/(1.0 - th);
  float d = length(u - id - o)*r;
  sc += (i < 1 ? 1.0 : 0.72 + 0.28*sin(T0*6.2831853/73.0*floor(60.0 + 90.0*h2(id + 77.0)) + 40.0*h) + 0.55*M.w*h2(id + 91.0))* (i == 0 ? 0.15 + 1.5*lum : i == 1 ? 0.40 + 0.9*lum : 0.95)*am*am*exp(-d*d/(R*R))*mix(vec3(0.65,0.86,1.0), vec3(1.0,0.93,0.82), h2(id + 5.0)); }
 // glow of the horizon
 float hz = 604.0 - p0.y, dx = (p0.x - 850.0);
 float gl = exp(-max(hz,0.0)/((24.0 + 30.0*exp(-dx*dx/300000.0))*0.92));
 vec3 hc = mix(vec3(50,78,94), vec3(240,184,136), exp(-dx*dx/290000.0));
 hc = mix(hc, vec3(255,232,176), exp(-dx*dx/60000.0));
 c = mix(c, hc/255.0, gl*mix(0.84,0.97,exp(-dx*dx/200000.0)));
 c += vec3(255,190,110)/255.0*0.34*G(vec2(dx/170.0, hz/42.0));
 c += vec3(150,88,60)/255.0*0.35*G(vec2(dx/560.0, hz/92.0));
 c += sc*(1.0 - 0.9*gl)*smoothstep(0.0,150.0,hz + 30.0);
 for (int i = ZERO; i < 26; i++){
  vec2 d = p - T[i].xy; if (dot(d,d) > 5000.0) continue;
  float s = T[i].z*(0.92 + 0.10*sin(T0*6.2831853/73.0*float(40 + i*7) + float(i)*2.4) + 0.32*M.w*h1(float(i) + floor(T0))*sin(3.14159*fract(T0))), l = dot(d,d), R = max(2.3*s, 0.8*px);
  c += vec3(0.85,0.98,1.0)*exp(-l/(R*R))*min(1.0, s*1.3) + vec3(0.10,0.50,0.60)*s*0.62*exp(-sqrt(l)/(6.5*s)); }
 return c;
}
// a peak: light on the side of the glow, bounded by a curling crest
float peak(vec2 p, vec2 a, float dir, float s){
 vec2 d = (p - a)/s; d.x *= dir; float y = max(d.y, 0.0);
 float e = d.x - (0.42*sin(min(y,1.5)*3.6)*exp(-y*0.9) - 0.55*y*y);
 return smoothstep(-0.10,0.16,e)*exp(-max(e,0.0)*1.5)*exp(-y*0.75); }

// sand mist in the wind: h = height above the crest, z = size
float dust(vec2 p, float h, float z){
 float tn = T0 - abs(p.x - 1020.0)/1500.0 + 73.0;                    // the puff leaves the summit with the note
 float g = 0.16 + 1.05*pow(0.5*music(mod(tn, 73.0)).y + 0.5*music(mod(tn - 0.28, 73.0)).y, 1.4);
 float t = iTime; vec2 u = vec2(p.x/z - t*62.0, h/z + 0.10*p.x/z);
 float n_0 = 0.0, n_1 = 0.0, n_2 = 0.0, n_3 = 0.0, n_4 = 0.0;
 for (int i = ZERO; i < 5; i++){
  if (i == 2) u += (vec2(n_0, n_1) - 0.5)*46.0;                    // billows, no threads
  float x = ns(i == 0 ? u/58.0 + vec2(0.0,t*0.16) : i == 1 ? u/58.0 + vec2(41.0,-t*0.13) : i == 2 ? u/vec2(64,34) + vec2(0.0,t*0.10) : i == 3 ? u/vec2(29,18) + 13.0 : u/vec2(13,9) + 31.0);n_0 = i == 0 ? x : n_0; n_1 = i == 1 ? x : n_1; n_2 = i == 2 ? x : n_2; n_3 = i == 3 ? x : n_3; n_4 = i == 4 ? x : n_4; }
 float a = n_2, b = n_3, k = n_4;
 float m = smoothstep(0.12,0.92, a*0.62 + b*0.28 + k*0.10), H = z*(9.0 + 34.0*g*(0.4 + a));
 float up = h > 0.0 ? exp(-h/H) : exp(h/(z*16.0));
 return uMist*up*g*(0.16 + 0.84*m); }
// rounded corner between two edges
float smin(float a, float b, float k){ float x = max(k - abs(a - b), 0.0)/k; return min(a, b) - x*x*k*0.25; }

void mainImage(out vec4 O, in vec2 F){
 vec2 R = iResolution.xy; float px = 1792.0/R.x;
 vec2 p = vec2(F.x*px, 604.0 - (F.y - R.y*0.410)*px), P0 = p;
 T0 = mod(iTime, 73.0); M = music(T0);
 { float a = T0*6.2831853/73.0; CAM = vec2(sin(a), 0.5 - 0.5*cos(a));
  // the walk: beats of the music (66 per minute), one footfall every 2 beats, left and right in 4
  float b = 11.0 + (T0 - 10.45)/(T0 < 10.45 ? 0.875 : 0.9054), st = b*3.14159265;
  float sd = sin(st*0.5 - 0.35), up = cos(st - 0.30) + 0.22*cos(2.0*st - 0.8);
  ADV = T0/73.0 - 0.32 + uWalk*0.0045*sin(st + 0.6);                // slow advance, with a small push at each step
  SW = uWalk*vec2(17.0*sd, 7.0*up);
  float ro = uWalk*(0.0085*sd + 0.0015*sin(st));                    // the hump rolls
  p -= vec2(896,604); p = vec2(p.x*cos(ro) - p.y*sin(ro), p.x*sin(ro) + p.y*cos(ro)) + vec2(896,604);
  p += uWalk*vec2(6.0*sd, 4.6*up); P0 = p; }
 p += uMouse * uParallax * 0.05;
 vec3 c = vec3(0);
 float X = p.x - 850.0, W = exp(-X*X/330000.0), aa = px, gr = h2(floor(F) + floor(fract(iTime)*30.0)*7.0) - 0.5;
 if (p.y < 616.0) c = sky(p, px);
 // mountains
 if (p.y > 535.0 && p.y < 616.0) {
  float fm0 = 0.0, fm1 = 0.0, fm2 = 0.0; for (int i = ZERO; i < 3; i++) { float x = fb(i == 0 ? vec2(p.x/62.0, 3.0) : i == 1 ? vec2(p.x/40.0, 9.0) : vec2((p.x + (p.y - 570.0)*1.7)/17.0, p.y/34.0)); fm0 = i == 0 ? x : fm0; fm1 = i == 1 ? x : fm1; fm2 = i == 2 ? x : fm2; }
  float n = fm0*30.0, r = abs(fm1 - 0.5)*14.0;
  float m1 = 612.0 - 42.0*smoothstep(960.0,1112.0,p.x)*(1.0 - smoothstep(1175.0,1345.0,p.x)) - (n - 14.0)*0.9*smoothstep(960.0,1090.0,p.x)*(1.0 - smoothstep(1200.0,1330.0,p.x)) - 7.0*exp(-abs(p.x - 1110.0)/14.0);
  float m2 = 611.0 - 21.0*exp(-pow((p.x - 620.0)/58.0,2.0)) - 9.0*exp(-pow((p.x - 745.0)/50.0,2.0)) - 9.0*exp(-pow((p.x - 975.0)/50.0,2.0)) - r*0.9;
  float a = smoothstep(-aa,aa,p.y - m2);
  c = mix(c, mix(vec3(168,122,98), vec3(244,200,146), exp(-X*X/26000.0))/255.0, a*0.80);
  float t = fm2; t = smoothstep(0.30,0.68,t)*(1.0 - smoothstep(1050.0,1210.0,p.x + (p.y - 570.0)*0.8)*0.75);
  a = smoothstep(-aa,aa,p.y - m1);
  c = mix(c, mix(vec3(92,84,92), vec3(196,152,122), t)/255.0, a*0.93);
 }
 // the three groups of painted dunes, front to back: place, wear, curves. Stops as soon as the pixel is covered
 vec3 Q0, Q1, Q2, Q3, Q4, Q5, Q6, Q7, Q8, Q9; float hf = 99.0, hm = 99.0, d, a, v; bool cov = false, hid = false;
 PL0 = P0; PL1 = P0; PL2 = P0;
 if (P0.y > 565.0){
 for (int i = ZERO; i < 3; i++){
  vec4 g = i == 2 ? vec4(11.0,4.0,0.12,38.0) : i == 1 ? vec4(26.0,8.0,0.20,58.0) : vec4(60.0,12.0,0.42,80.0);
  float k = i == 2 ? 3.5 : i == 1 ? 6.0 : 7.0; vec2 q = near(P0 + CAM*g.xy, g.z), e = vec2(0);
  for (int j = ZERO; j < 4; j++){ float n = ns(q/(j < 2 ? g.w : g.w*0.27) + (j == 0 ? 5.0 : j == 1 ? 71.0 : j == 2 ? 9.0 : 33.0)) - 0.5;
   n *= j < 2 ? k : k*0.30; e += (j & 1) == 0 ? vec2(n,0) : vec2(0,n); }
  q += e; PL0 = i == 0 ? q : PL0; PL1 = i == 1 ? q : PL1; PL2 = i == 2 ? q : PL2;
  int j1 = i == 0 ? 3 : i == 1 ? 12 : 14;
  for (int j = i == 0 ? 0 : i == 1 ? 3 : 12; j < j1; j++) {
   vec2 x = S(j < 11 ? j : j == 11 ? 5 : j - 1, j == 2 || j == 5 || j == 9 ? q.y : j == 11 ? min(q.y, 704.0) : q.x);
   SV0 = j == 0 ? x : SV0; SV1 = j == 1 ? x : SV1; SV2 = j == 2 ? x : SV2; SV3 = j == 3 ? x : SV3; SV4 = j == 4 ? x : SV4; SV5 = j == 5 ? x : SV5; SV6 = j == 6 ? x : SV6; SV7 = j == 7 ? x : SV7; SV8 = j == 8 ? x : SV8; SV9 = j == 9 ? x : SV9; SV10 = j == 10 ? x : SV10; SV11 = j == 11 ? x : SV11; SV12 = j == 12 ? x : SV12; SV13 = j == 13 ? x : SV13; }
  if (i == 0){ hf = -(smin(D(SV0, q), D(SV1, q), 15.0) + 2.0); cov = hf < -(aa + 1.7); if (cov) break; }
  if (i == 1){ hm = -(q.x < 575.0 ? D(SV4, q) : q.x < 1122.0 ? D(SV7, q) : D(SV10, q)); hid = hm < -14.0 && (q.x < 500.0 || q.x > 640.0); if (hid) break; }
 }
 if (!cov){
 if (hid) c = vec3(0.30,0.27,0.27);
 else {
 // the sea of dunes, near to far
 float A = 1.0; vec3 sea = vec3(0);
 for (int i = 18; i >= ZERO; i--){
  float fi = float(i), s = 2.2*pow(1.19, fi), yb = 603.0 + s*1.02;
  if (P0.y < 594.0 + s*0.12) continue;
  p = near(P0 + CAM*vec2(0.13,0.05)*s, 0.0045*s);
  float L = s*(7.5 + 9.0*exp(-s/9.0)), u = p.x/L + h1(fi + 3.0)*9.0; u += 0.55*(ns(vec2(u*0.9, fi*3.7)) - 0.5);
  float id = floor(u + 0.5), f = u - id, hh = 0.22 + 0.50*h1(id*1.7 + fi*7.1);
  float af = sqrt(f*f*4.0 + 0.0060) - 0.04, ys = yb - s*(hh*pow(max(1.0 - af, 0.0), 1.7) + 0.16*(ns(vec2(p.x/L*2.3, fi + 50.0)) - 0.5));
  float d = p.y - ys, a = smoothstep(-0.7*aa,0.7*aa,d);
  if (a <= 0.0) continue;
  float side = (id - u)*L + p.x > 850.0 ? -1.0 : 1.0;
  float li = peak(vec2(f*L, p.y), vec2(0.0, yb - s*hh), side, s*1.35);
  float v = 0.06 + 0.17*smoothstep(0.2*s,1.1*s,d) + 0.74*li*li*(0.25 + 0.75*W)*step(0.3,h1(id + fi*2.0));
  v += (0.66*W + 0.10)*exp(-max(d,0.0)/(0.8*aa + 0.035*s));
  float far = exp(-(p.y - 604.0)/19.0);
  vec3 k = sand(v + 0.20*far, W*1.15 - 0.10*smoothstep(200.0,500.0,abs(X)));
  k = mix(k, mix(vec3(36,76,96), mix(vec3(206,156,124), vec3(255,216,160), exp(-X*X/50000.0)), W)/255.0, far*(0.45 + 0.25*W));
  sea += A*a*k; A *= 1.0 - a; if (A < 0.004) break;
 }
 c = c*A + sea;
 p = PL2;
 // left back dune
 d = D(SV13, p); a = smoothstep(-aa,aa,d);
 v = 0.08 + 0.22*smoothstep(20.0,75.0,d)*smoothstep(80.0,380.0,p.x) + 0.86*pow(peak(p, vec2(335,627), 1.0, 62.0),1.8)*(1.0 - smoothstep(660.0,712.0,p.y)*0.8) + 0.10*G((p - vec2(290,722))/vec2(62,14)) + 0.25*exp(-max(d,0.0)/2.0);
 Q0 = vec3(v, 0.75*smoothstep(150.0,420.0,p.x), a*(1.0 - smoothstep(520.0,600.0,p.x)));
 // two dunes on the right
 {
  float s1 = 660.0 + (p.x < 1385.0 ? 42.0*(1.0 - exp(-(sqrt((1385.0 - p.x)*(1385.0 - p.x) + 120.0) - 9.0)/95.0)) : 46.0*(1.0 - exp(-(sqrt((1385.0 - p.x)*(1385.0 - p.x) + 120.0) - 9.0)/190.0)));
  d = p.y - s1; a = smoothstep(-aa,aa,d);
  v = 0.10 + 0.16*smoothstep(10.0,60.0,d) + 0.74*pow(peak(p, vec2(1385,660), -1.0, 62.0),1.7) + 0.22*exp(-max(d,0.0)/2.0);
  Q1 = vec3(v, 0.62 - (p.x - 1385.0)/500.0, a*smoothstep(1150.0,1210.0,p.x));
  s1 = 684.0 + (p.x < 1602.0 ? 62.0*(1.0 - exp(-(sqrt((1602.0 - p.x)*(1602.0 - p.x) + 200.0) - 12.0)/130.0)) : 80.0*(1.0 - exp(-(sqrt((1602.0 - p.x)*(1602.0 - p.x) + 200.0) - 12.0)/230.0)));
  d = p.y - s1; a = smoothstep(-aa,aa,d);
  v = 0.05 + 0.13*smoothstep(10.0,80.0,d)*(1.0 - smoothstep(1500.0,1750.0,p.x)) + 0.66*pow(peak(p, vec2(1602,684), -1.0, 88.0),1.7) + 0.20*exp(-max(d,0.0)/2.0);
  Q2 = vec3(v, 0.55, a*smoothstep(1200.0,1300.0,p.x));
 }
 // centre dunes
 d = D(SV12, p); a = smoothstep(-aa,aa,d);
 v = 0.09 + 0.13*smoothstep(4.0,40.0,d) + 0.64*exp(-max(d,0.0)/2.2) + 0.50*G((p - vec2(935,690) - vec2(-(p.y - 690.0)*0.9,0))/vec2(26,30)) + 0.30*peak(p, vec2(970,643), -1.0, 40.0);
 Q3 = vec3(v, 1.0, a*smoothstep(570.0,640.0,p.x)*(1.0 - smoothstep(1100.0,1140.0,p.x)));
 }
 p = PL1;
 // valley behind the bowl
 d = D(SV6, p); a = smoothstep(-aa,aa,d);
 { float e = p.x - SV5.x - max(p.y - 700.0, 0.0)*3.0;
 v = 0.13 + 0.80*exp(-pow(max(e - (p.y - 652.0)*0.75,0.0)/34.0,1.4))*smoothstep(-6.0,2.0,d) + 0.60*exp(-max(d,0.0)/2.2) + 0.26*smoothstep(14.0,60.0,p.y - 668.0)*(1.0 - smoothstep(640.0,800.0,p.x));
 v += 0.45*smoothstep(26.0,0.0,abs(p.y - SV7.x))*(1.0 - smoothstep(560.0,760.0,p.x)); }
 Q4 = vec3(v, 1.0, a*step(SV11.x - 6.0, p.x)*(1.0 - smoothstep(880.0,905.0,p.x)));
 // the bowl
 d = D(SV7, p); a = smoothstep(-aa,aa,d);
 v = 0.13 + 0.70*exp(-max(d,0.0)/2.0)*(1.0 - 0.5*smoothstep(1000.0,1120.0,p.x)) + 0.55*exp(-max(d,0.0)/12.0)*(1.0 - smoothstep(600.0,840.0,p.x)) - 0.08*smoothstep(10.0,70.0,d);
 { vec2 q = p - vec2(1020,694); q = vec2(q.x*0.90 - q.y*0.42, q.x*0.42 + q.y*0.90); v += 0.34*exp(-q.x*q.x/2600.0 - q.y*q.y/42.0);
 float rx = SV9.x, e = rx - p.x;             // lit slip face
 float lx = 1064.0 + 70.0*pow(clamp((752.0 - p.y)/88.0,0.0,1.0),1.6);
 float fc = smoothstep(-6.0,22.0,p.x - lx)*smoothstep(655.0,690.0,p.y);
 v = mix(v, 0.60 + 0.12*sin((p.y + p.x*0.5)*0.05) + 0.22*exp(-abs(e)/5.0), fc);
 v += 0.10*smoothstep(700.0,745.0,p.y)*smoothstep(960.0,1060.0,p.x)*(1.0 - fc);
 a *= step(600.0,p.x)*smoothstep(-aa,aa,e); }
 Q5 = vec3(v, 1.0, a);
 // right hero
 {
  vec2 s = SV9; float e = p.y > 762.0 ? (p.x - 1040.0 + (p.y - 762.0)*5.0)*0.196 : (p.x - s.x)/sqrt(1.0 + s.y*s.y), t = D(SV10, p);
  d = smin(t, e, 9.0); a = smoothstep(-aa,aa,d);
  vec2 q = p - vec2(1165,690); float k = q.y - q.x*0.62;
  v = 0.07 + 0.40*smoothstep(-22.0,72.0,k)*(1.0 - smoothstep(110.0,300.0,q.x*0.55 + q.y*0.6)*0.75);
  v += 0.10*G((p - vec2(1330,790))/vec2(170,38)) - 0.05*smoothstep(1400.0,1700.0,p.x);
  v += 0.26*exp(-max(t,0.0)/2.2)*(1.0 - 0.6*smoothstep(1150.0,1300.0,p.x)) + 0.16*exp(-max(t,0.0)/16.0)*smoothstep(1350.0,1500.0,p.x)*(1.0-smoothstep(1600.0,1792.0,p.x));
  Q6 = vec3(v, 0.12, a);
 }
 // lit band
 d = D(SV8, p); a = mix(smoothstep(-aa,aa,d), smoothstep(-34.0,10.0,d), 1.0 - smoothstep(640.0,740.0,p.x));
 v = 0.84 - 0.32*smoothstep(700.0,800.0,p.x)*smoothstep(0.0,26.0,d) - 0.10*smoothstep(760.0,850.0,p.y) + 0.10*exp(-abs(d)/3.0) - 0.22*exp(-pow((p.x - 775.0 - (p.y - 790.0)*0.6)/18.0,2.0));
 Q7 = vec3(v, 1.0, a*step(510.0,p.x)*(1.0 - smoothstep(900.0,960.0,p.x)));
 // left hero, back part
 { vec2 s = SV5; float e = (s.x - p.x)/sqrt(1.0 + s.y*s.y), t = D(SV4, p);
 d = smin(t, p.y < 706.0 ? e : 512.0 - p.x, 11.0); a = smoothstep(-aa,aa,d);
 v = 0.09 + 0.14*smoothstep(8.0,45.0,t)*smoothstep(150.0,480.0,p.x) + 0.20*exp(-max(t,0.0)/2.0)*smoothstep(0.0,400.0,p.x) + 0.34*exp(-max(d,0.0)/2.0);
 Q8 = vec3(v, 0.15 + 0.3*smoothstep(400.0,560.0,p.x), a*step(p.x, 575.0)); }
 // left hero, front part
 { d = smin(D(SV3, p), (721.0 - p.x) - 0.006*(p.y - 795.0)*(p.y - 795.0), 26.0); a = smoothstep(-aa,aa,d);
 float t = p.y - SV3.x;
 v = 0.05 + 0.24*exp(-max(t,0.0)/26.0)*smoothstep(150.0,480.0,p.x) + 0.20*G((p - vec2(530,850))/vec2(260,60)) + 0.12*G((p - vec2(250,960))/vec2(200,60));
 v += 0.42*smoothstep(560.0,705.0,p.x)*smoothstep(782.0,850.0,p.y) + 0.45*exp(-max(d,0.0)/2.0)*smoothstep(380.0,520.0,p.x) + 0.10*exp(-max(d,0.0)/2.0);
 Q9 = vec3(v, 0.10 + 0.9*smoothstep(560.0,700.0,p.x)*smoothstep(740.0,850.0,p.y) + 0.8*exp(-max(d,0.0)/3.0)*smoothstep(380.0,520.0,p.x), a*step(p.x,726.0)); }
 for (int i = hid ? 4 : 0; i < 10; i++) { vec3 x = i == 0 ? Q0 : i == 1 ? Q1 : i == 2 ? Q2 : i == 3 ? Q3 : i == 4 ? Q4 : i == 5 ? Q5 : i == 6 ? Q6 : i == 7 ? Q7 : i == 8 ? Q8 : Q9; c = mix(c, sand(x.x, x.y), x.z); }
 }
 // sand mist: middle dunes, then foreground, in one loop
 float DU0, DU1; DU0 = 0.0; DU1 = 0.0;
 for (int i = ZERO; i < 2; i++){
  float h = i == 0 ? hm : hf; if (h < (i == 0 ? -40.0 : -78.0) || h > (i == 0 ? 60.0 : 80.0)) continue;
  float x = dust(i == 0 ? PL1 + 300.0 : PL0, h, i == 0 ? 0.55 : 1.0)*(1.0 - smoothstep(i == 0 ? 22.0 : 34.0, i == 0 ? 60.0 : 80.0, h)); DU0 = i == 0 ? x : DU0; DU1 = i == 1 ? x : DU1; }
 c += (1.0 - c)*mix(vec3(0.20,0.27,0.32), vec3(1.0,0.74,0.47), W)*(0.08 + 0.50*W*W)*DU0*smoothstep(0.0,60.0,abs(PL1.x - 590.0));
 p = PL0;
 // foreground dune
 if (hf < aa + 1.0) {
  float fn0 = 0.0, fn1 = 0.0, fn2 = 0.0; for (int i = ZERO; i < 3; i++) { float x = ns(i == 0 ? p/vec2(40,26) : i == 1 ? p/vec2(130,60) + 9.0 : p/vec2(17,12) + 4.0) - 0.5; fn0 = i == 0 ? x : fn0; fn1 = i == 1 ? x : fn1; fn2 = i == 2 ? x : fn2; }
  float n1 = fn0, n2 = fn1, n3 = fn2;
  float cx = SV2.x + n1*15.0*smoothstep(765.0,840.0,p.y) + n3*11.0*smoothstep(755.0,800.0,p.y);
  d = -hf; a = smoothstep(-aa - 0.8,aa + 1.6,d);
  float dd = max(d, 0.0), se = p.x - cx, e = abs(se), z = 1.0 + dd/90.0;
  float sd = smoothstep(-(3.0 + 13.0*exp(-dd/16.0))*z, (4.0 + 9.0*exp(-dd/16.0))*z, se);          // 0 left face, 1 right face
  bool left = se < 0.0;
  float Dn = left ? dd + 34.0 + 22.0*exp(-e/80.0) : dd + 30.0 + 150.0*(1.0 - exp(-e/120.0)) ;
  float K = 112.0;
  float ph = K*log(Dn) + n1*4.2 + n2*13.0 + n3*2.2, sp = 6.2832*Dn/K;
  if (!left) { Dn = dd + 40.0; ph = 112.0*log(Dn) + 78.0*exp(-e/125.0) + n1*3.4 + n2*7.0 + n3*1.3; sp = 6.2832/(112.0/Dn + 0.45*exp(-e/125.0)); }
  ph -= T0*6.2831853*11.0/73.0;                      // the ripples creep with the wind
  float w = 0.5 + 0.5*sin(ph + 0.6*sin(ph)); w = w*w - 0.36;
  float am = smoothstep(2.0, 4.5, sp/px)*(0.55 + 0.9*(n2 + 0.5));
  float vl = 0.98*exp(-dd/(38.0 + 40.0*G(vec2((p.x - 965.0)/130.0,0.0))))*(0.24 + 0.76*smoothstep(330.0,880.0,p.x)) + 0.09;
  vl += 0.16*exp(-dd/120.0)*smoothstep(250.0,700.0,p.x);
  vl += w*am*(0.10 + 0.27*exp(-dd/95.0)) + 0.10*exp(-e/(5.0*z))*exp(-dd/90.0);
  vl *= 1.0 - 0.45*smoothstep(930.0,1040.0,p.y);
  float vr = 0.02 + 0.50*exp(-dd/50.0)*(1.0 - 0.45*smoothstep(1350.0,1792.0,p.x))*(0.45 + 0.55*smoothstep(0.0,110.0,e)) + 0.44*exp(-dd/8.0)*(1.0 - smoothstep(1060.0,1420.0,p.x));
  vr += 0.12*G((p - vec2(1330,925))/vec2(230,60));
  vr += w*am*(0.10 + 0.13*exp(-dd/80.0)); vr = max(vr, 0.0);
  vl *= 1.0 - 0.34*exp(-e/60.0)*smoothstep(4.0,46.0,dd); vr += 0.24*exp(-e/70.0)*exp(-dd/42.0) + 0.05*exp(-e/90.0)*exp(-dd/120.0);
  vl *= 0.93 + 0.20*M.x*exp(-dd/90.0); vr *= 0.94 + 0.16*M.x;
  c = mix(c, mix(sand(vl, smoothstep(420.0,800.0,p.x)*exp(-dd/130.0) + 0.18), sand(vr, 0.9*exp(-dd/13.0)*(1.0 - smoothstep(1080.0,1420.0,p.x))), sd), a);
 }
  c += (1.0 - c)*mix(vec3(0.24,0.33,0.40), vec3(1.0,0.76,0.49), exp(-pow((p.x - 960.0)/420.0,2.0)))*(0.12 + 0.88*exp(-pow((p.x - 990.0)/330.0,2.0)))*0.95*DU1;
 }
 c = mix(c, mix(vec3(44,74,90), vec3(250,206,152), W)/255.0, 0.22*exp(-abs(P0.y - 604.0)/5.0));
 p = P0;
 // glow over the sand, grain, vignette
 c += vec3(255,176,96)/255.0*0.15*G(vec2(X/250.0,(p.y - 604.0)/(p.y > 604.0 ? 34.0 : 60.0)));
 c *= 1.0 + gr*0.07; c += gr*0.008;
 vec2 q = F/R - 0.5; c *= 1.0 - 0.55*smoothstep(0.38,0.75,length(q*vec2(1.0,0.86)));
 c *= smoothstep(0.0,1.8,T0)*smoothstep(73.0,71.2,T0);          // night falls between two journeys
 O = vec4(c, 1.0);
}
`;
