// Zeichnung der Kugel auf der Grafikkarte (GLSL): eine dünne, klare Hülle, in der Flüssigkeit schwappt und Tinte treibt.
// Die Farben kommen aus css/theme.css, Größe, Atem und Zeit aus orb.js.

export const VERTEX = "attribute vec2 a; void main() { gl_Position = vec4(a, 0., 1.); }";

export const FRAGMENT = `
precision highp float;
uniform vec2 center;      // Mitte in Pixeln
uniform float radius;     // in Pixeln
uniform float breath;     // 0 ausgeatmet, 1 eingeatmet
uniform float voice, dim, time;
uniform vec3 hot, mid;                        // Schein um die Kugel
uniform vec3 inkBlue, inkViolet, inkDeep;     // Tinte

float hash(vec3 p) { p = fract(p * .3183099 + .1); p *= 17.; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float noise(vec3 x) {
  vec3 i = floor(x), f = fract(x);
  f = f * f * f * (f * (f * 6. - 15.) + 10.);
  return mix(mix(mix(hash(i), hash(i + vec3(1, 0, 0)), f.x), mix(hash(i + vec3(0, 1, 0)), hash(i + vec3(1, 1, 0)), f.x), f.y),
             mix(mix(hash(i + vec3(0, 0, 1)), hash(i + vec3(1, 0, 1)), f.x), mix(hash(i + vec3(0, 1, 1)), hash(i + vec3(1, 1, 1)), f.x), f.y), f.z);
}
float cloud(vec3 p) {
  float a = .55, s = 0.;
  for (int i = 0; i < 3; i++) { s += a * noise(p); p = p * 2. + vec3(3.1, 1.7, 5.3); a *= .42; }
  return s;
}
// Langsames Kreisen, dazu ein kaum merkliches Weiterziehen, damit sich kein Bild wiederholt
vec3 drift(float k) { float a = time * .5236; return .55 * k * vec3(cos(a), sin(a), sin(a + 1.)) + vec3(0., 0., time * .008); }

vec3 ink(vec3 n, float r, float z) {
  vec3 col = mix(vec3(.96, .95, 1.), vec3(.84, .84, 1.), r * r);
  for (int i = 0; i < 3; i++) {                 // drei Tiefen: hinten blass, vorn kräftig
    float d = float(i) / 2.;
    vec3 p = vec3(n.xy, z * mix(-.6, 1., d)) * mix(1.05, .85, d) + vec3(0., -.16 * breath, float(i) * 4.);
    vec3 q = vec3(cloud(p * 1.1 + drift(.2)), cloud(p * 1.1 + vec3(5.2, 1.3, 2.8) - drift(.18)), cloud(p * 1.1 + vec3(1.7, 9.2, 3.3))) - .5;
    vec3 w = p + 2.1 * q;
    vec2 q2 = vec2(cloud(w * 1.2 + vec3(2.)), cloud(w * 1.2 + vec3(8.3, 2.8, 4.))) - .5;
    float f = cloud(w + 1.6 * vec3(q2, 0.) + drift(.12));
    float body = smoothstep(.27, .56, f);
    float plume = pow(.5 + .5 * sin(f * 34. + 3. * q2.x), 2.) * smoothstep(.34, .5, f);   // feine helle Fahnen
    vec3 tone = mix(inkBlue, inkViolet, smoothstep(-.12, .14, q.x + .5 * q2.y));
    tone = mix(tone, inkDeep, smoothstep(.60, .80, f) * .75);
    float k = mix(.35, .95, d);
    col = mix(col, tone, body * k * .88);
    col = mix(col, mix(tone, vec3(.93, .92, 1.), .75), plume * k * .38);
    col = mix(col, vec3(1., .86, .98), smoothstep(.06, .22, q2.x) * .3 * d);
  }
  return col;
}

// Nicht ganz rund: der Umriss wabert langsam wie ein Wassertropfen in der Schwerelosigkeit
float wobble(float a) {
  return .018 * sin(2. * a + time * .23) + .011 * sin(3. * a - time * .31 + 1.) + .005 * sin(5. * a + time * .19 + 2.);
}

void over(inout vec4 below, vec3 color, float alpha) { below = vec4(mix(below.rgb, color, alpha), mix(below.a, 1., alpha)); }

void main() {
  vec2 p = (gl_FragCoord.xy - center) / radius;
  p /= 1. + wobble(atan(p.y, p.x)) * min(dot(p, p), 1.);
  float r = length(p);
  // Nur ein Hauch von Schein, ganz außen auf null, damit kein Rand entsteht
  float halo = exp(-max(r - 1., 0.) * 3.2) * smoothstep(2.6, 1., r) * (.07 + .05 * breath + .05 * voice) * smoothstep(.8, 1., r);
  vec4 result = vec4(mix(mid, hot, .5 + .5 * clamp(p.y - p.x, -1., 1.)) * halo, halo);      // Farbe mit Deckkraft multipliziert
  if (r < 1.) {
    float z = sqrt(max(1. - r * r, 0.)), soft = 3. / radius;
    vec3 n = vec3(p, z);
    float lit = smoothstep(-.5, .9, dot(n, normalize(vec3(-.5, .6, .62))));                // Licht von oben links
    float rim = pow(1. - z, 3.);

    // Flüssigkeit: der Spiegel schwappt langsam und wird leicht von oben gesehen, deshalb eine Ellipse
    float tilt = (.13 + .10 * voice) * sin(time * .83) + .05 * sin(time * 1.31 + 1.);
    float level = .30 + .05 * breath + tilt * p.x + .014 * sin(p.x * 5. + time * 1.1) + .008 * sin(p.x * 9. - time * 1.7);
    float reach = sqrt(max(.95 - p.x * p.x - level * level, 0.));
    float front = level - .17 * reach, back = level + .17 * reach;
    float inside = 1. - smoothstep(.965 - soft, .965, r);                                  // die Hülle ist hauchdünn
    float body = (1. - smoothstep(front - soft, front + soft, p.y)) * inside;
    float mirror = (1. - smoothstep(back - soft, back + soft, p.y)) * inside * (1. - body);

    // Hülle: fast unsichtbar, nur zum Rand hin zu sehen
    over(result, vec3(.80, .82, 1.), .035 + .30 * rim);

    // Tinte treibt in der Flüssigkeit; zum Rand hin gebrochen wie durch eine Linse
    vec3 col = ink(vec3(p * (1. - .30 * z) * 1.25, z), r, z);
    float dense = smoothstep(.12, .62, 1. - min(col.r, min(col.g, col.b)));
    col = mix(vec3(dot(col, vec3(.33))), col, 1.25);
    col = mix(vec3(.60, .60, 1.), col, .25 + .75 * dense) * mix(.70, 1.04, lit);
    float depth = clamp((front - p.y) * 1.6, 0., 1.);
    over(result, col, body * (.20 + .12 * depth + .38 * dense + .22 * rim));
    // Licht sammelt sich unten gegenüber der Lichtquelle, wie bei einem gefüllten Glas
    vec2 c = p - vec2(.34, -.58);
    over(result, vec3(.80, .86, 1.), body * .26 * exp(-dot(c, c) * 9.));

    // Spiegel: heller, mit feiner Kante vorn und hinten
    over(result, mix(vec3(.60, .76, 1.), vec3(.78, .66, 1.), .5 + .5 * p.x), mirror * (.16 + .14 * lit));
    float line = exp(-pow((p.y - front) / .013, 2.)) * .34 + exp(-pow((p.y - back) / .012, 2.)) * .13;
    over(result, vec3(.90, .92, 1.), line * inside * smoothstep(0., .12, reach));

    // Hülle vorn: schmaler Rand und eine gebogene Spiegelung statt eines Leuchtpunkts
    float ring = smoothstep(.90, .985, r);
    over(result, vec3(.86, .88, 1.), ring * (.18 + .38 * lit));
    float arc = exp(-pow((r - .84) / .030, 2.)) * smoothstep(.93, .995, dot(p / max(r, .001), normalize(vec2(-.62, .78))));
    over(result, vec3(1.), arc * .42);
    result *= 1. - smoothstep(1. - 2.5 / radius, 1., r) * (1. - halo);
  }
  result *= mix(.45, 1., dim);
  result.rgb += (hash(vec3(gl_FragCoord.xy, 1.)) - .5) * .012 * result.a;    // feines Korn gegen Farbstufen
  gl_FragColor = result;
}`;
