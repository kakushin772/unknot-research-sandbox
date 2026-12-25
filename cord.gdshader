shader_type spatial;
render_mode unshaded;

void fragment() {
	float center = clamp(NORMAL.z, 0.0, 1.0);
	float edge = smoothstep(0.32, 0.49, center);
	vec3 color = mix(vec3(0.014, 0.28, 0.28), vec3(0.23, 0.89, 0.69), center);
	float gleam = pow(max(0.0, dot(normalize(vec3(-0.3,0.34,1.0)), NORMAL)), 15.0);
	ALBEDO = mix(vec3(0.008,0.025,0.04), color + vec3(0.30)*gleam, edge);
}
