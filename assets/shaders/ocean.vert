#version 330
in vec4 p3d_Vertex;
uniform mat4 p3d_ModelViewProjectionMatrix;
uniform vec4 waterA; // amplitude, wavelength, speed, choppiness
uniform vec4 waterB; // directionRadians, detail, roughness, reflectivity
uniform float waterTime;
out vec3 vPosition;
out float vCrest;
out vec2 vOceanUV;

float contribution(vec2 xy, float amp, float freq, float speed, vec2 dir, float phase) {
    return amp * sin(dot(xy, dir) * freq - speed * waterTime + phase);
}
void main() {
    vec3 p = p3d_Vertex.xyz;
    vec2 dir = vec2(cos(waterB.x),sin(waterB.x));
    float k = 6.2831853 / max(2.0,waterA.y);
    vec2 pos = p.xy;
    float phase = dot(pos,dir)*k - waterA.z*waterTime;
    float z = contribution(pos, .53*waterA.x, k, waterA.z, dir, 0.0);
    z += contribution(pos, .25*waterA.x, k*1.71, waterA.z*.81, vec2(-dir.y,dir.x), 1.9);
    z += contribution(pos, .14*waterA.x, k*2.43, waterA.z*1.31, normalize(vec2(.71,.71)), 2.7);
    z += contribution(pos, .08*waterA.x, k*3.89, waterA.z*1.74, normalize(vec2(-.96,.28)), -.8);
    p.z += z;
    // Gentle horizontal Gerstner displacement gives the wavelets sloping fronts.
    p.xy += waterA.x*waterA.w * (dir*.27*cos(phase) + vec2(-dir.y,dir.x)*.08*cos(1.7*phase));
    vPosition = p;
    vCrest = z / max(waterA.x,.01);
    vOceanUV = pos * .115;
    gl_Position = p3d_ModelViewProjectionMatrix * vec4(p,1.0);
}
