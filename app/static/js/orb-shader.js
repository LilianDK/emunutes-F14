// Zeichnung der Kugel auf der Grafikkarte (GLSL): Tinte, die in Milchglas wie in Wasser verläuft.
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

void main() {
  vec2 p = (gl_FragCoord.xy - center) / radius;
  p /= 1. + wobble(atan(p.y, p.x)) * min(dot(p, p), 1.);
  float r = length(p);
  // Schein: weitet sich beim Einatmen; ganz außen auf null, damit kein Rand entsteht
  float halo = exp(-max(r - 1., 0.) * (2.2 - .8 * breath)) * smoothstep(3.4, 1., r) * (.30 + .28 * breath + .15 * voice) * dim;
  vec3 glow = mix(mid, hot, .5 + .5 * clamp(p.y - p.x, -1., 1.));
  halo *= mix(.50, 1., smoothstep(.75, 1., r));                // hinter der Kugel schwächer, damit die Sterne durchscheinen
  vec4 result = vec4(glow * halo, halo);                       // Farbe mit Deckkraft multipliziert
  if (r < 1.) {
    float z = sqrt(max(1. - r * r, 0.));
    vec3 n = vec3(p, z);
    vec3 col = ink(n, r, z);
    // Glas: Schatten unten rechts, Licht von innen, matter Glanz oben links, heller Rand; die Mitte ist etwas durchsichtig
    col *= mix(.70, 1.04, smoothstep(-.35, .75, dot(n, normalize(vec3(-.5, .6, .62)))));
    col += vec3(.90, .88, 1.) * (.07 * breath + .05 * voice) * exp(-r * r * 2.5);
    vec2 g = p - vec2(-.38, .46);
    col = mix(col, vec3(1.), .5 * exp(-dot(g, g) * 11.));
    col = mix(col, vec3(.96, .96, 1.), pow(1. - z, 3.5) * .55);
    float cover = mix(.70, .94, pow(1. - z, 1.3)) * (1. - smoothstep(1. - 2.5 / radius, 1., r)) * mix(.45, 1., dim);
    result = mix(result, vec4(clamp(col, 0., 1.), 1.), cover);
  }
  result.rgb += (hash(vec3(gl_FragCoord.xy, 1.)) - .5) * .012 * result.a;    // feines Korn gegen Farbstufen
  gl_FragColor = result;
}`;
