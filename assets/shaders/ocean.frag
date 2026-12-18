#version 330
in vec3 vPosition;
in float vCrest;
in vec2 vOceanUV;
out vec4 fragColor;
uniform sampler2D oceanNormal;
uniform vec4 waterA; // amplitude, length, speed, choppiness
uniform vec4 waterB; // direction, detail, roughness, reflectivity
uniform vec4 waterC; // normal strength, foam, foam threshold, sparkle
uniform vec4 waterD; // alpha, edge foam, depth tint, reserved
uniform vec3 waterDeep;
uniform vec3 waterMid;
uniform vec3 waterCrest;
uniform vec3 waterCamera;
uniform vec4 waterBounds; // arena half width / height, foam inner margin, extent
uniform float waterTime;

float saturate(float x){return clamp(x,0.0,1.0);}
void main(){
    vec2 uv=vOceanUV;
    vec2 flow=vec2(cos(waterB.x),sin(waterB.x));
    vec3 m1=texture(oceanNormal,uv*1.9 + flow*waterTime*.035).rgb*2.0-1.0;
    vec3 m2=texture(oceanNormal,uv*3.8 - flow.yx*waterTime*.058 + vec2(.32,.19)).rgb*2.0-1.0;
    vec3 m3=texture(oceanNormal,uv*.65 + vec2(waterTime*.009,waterTime*.018)).rgb*2.0-1.0;
    float normalPower=waterC.x * (.18 + .12*waterB.y);
    vec3 fine=normalize(vec3((m1.xy*.5 + m2.xy*.35 + m3.xy*.15)*normalPower,1.0));
    vec3 geom=normalize(cross(dFdx(vPosition),dFdy(vPosition)));
    if (geom.z<0.0) geom=-geom;
    vec3 N=normalize(mix(geom,fine,.72));
    vec3 V=normalize(waterCamera-vPosition);
    vec3 sun=normalize(vec3(-.36,.42,.83));
    vec3 halfVec=normalize(V+sun);
    float nv=saturate(dot(N,V));
    float fresnel=pow(1.0-nv,4.4);
    float light=saturate(dot(N,sun))*.42 + .58;
    float waveMix=smoothstep(-.9,.8,vCrest);
    vec3 pigment=mix(waterDeep,waterMid,.37 + waveMix*.48);
    pigment=mix(waterMid,pigment,waterD.z);
    float noise=m1.z*.15+m2.z*.08;
    pigment *= (1.0+noise*.20) * light;
    vec3 skyColor=mix(vec3(.22,.42,.57),vec3(.77,.88,.96),saturate(N.z*.36+fresnel*.65));
    float reflectionWeight=saturate(waterB.w*.22 + fresnel*waterB.w*.78);
    vec3 color=mix(pigment,skyColor,reflectionWeight);
    float glossFactor=clamp(1.0-waterB.z,.08,.97);
    float spec=pow(saturate(dot(N,halfVec)),mix(9.0,190.0,glossFactor));
    float glitter=pow(saturate(dot(normalize(vec3(m2.xy*.48+.04,1.0)),halfVec)),64.0);
    color+=vec3(1.0,.97,.87)*(spec*.95 + glitter*waterC.w*.14);
    // White foam follows moving wave crests, not an artificial solid strip.
    float rough=m1.x*.20+m2.y*.12;
    float foam=smoothstep(waterC.z-.13,waterC.z+.19,vCrest*.46+.5+rough);
    foam*=waterC.y*.49;
    vec2 shore=abs(vPosition.xy)-waterBounds.xy;
    float edgeDistance=max(shore.x,shore.y);
    float shoreFoam=(1.0-smoothstep(.35,2.5,edgeDistance)) * waterD.y*.18;
    float movingShore=.58+.42*sin(vPosition.x*.73 + vPosition.y*.57-waterTime*1.7+m1.x);
    foam=saturate(foam+shoreFoam*movingShore);
    color=mix(color,waterCrest,foam);
    // Opaque by default; adjustable for stylized shallow-water scenes.
    fragColor=vec4(clamp(color,0.0,1.0),waterD.x);
}
