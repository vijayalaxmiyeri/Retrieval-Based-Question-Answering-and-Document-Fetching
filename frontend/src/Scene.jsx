import { useEffect, useRef } from 'react';
import * as THREE from 'three';

export default function Scene() {
  const mount = useRef(null);
  useEffect(() => {
    const host = mount.current;
    if (!host) return;
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(60, host.clientWidth / host.clientHeight, 0.1, 100);
    camera.position.z = 8;
    const renderer = new THREE.WebGLRenderer({ alpha: true, antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    renderer.setSize(host.clientWidth, host.clientHeight);
    host.appendChild(renderer.domElement);

    const geometry = new THREE.IcosahedronGeometry(2.05, 2);
    const material = new THREE.MeshStandardMaterial({
      color: 0x6c72ff, metalness: 0.55, roughness: 0.22,
      wireframe: true, transparent: true, opacity: 0.55
    });
    const orb = new THREE.Mesh(geometry, material);
    scene.add(orb);
    const inner = new THREE.Mesh(
      new THREE.IcosahedronGeometry(1.25, 1),
      new THREE.MeshBasicMaterial({ color: 0x22d3ee, wireframe: true, transparent: true, opacity: 0.22 })
    );
    scene.add(inner);
    const knotGeometry = new THREE.TorusKnotGeometry(2.55, 0.018, 180, 8, 2, 5);
    const knotMaterial = new THREE.MeshBasicMaterial({ color: 0x38d9ed, transparent: true, opacity: 0.30 });
    const knot = new THREE.Mesh(knotGeometry, knotMaterial);
    knot.rotation.x = Math.PI / 2.8;
    scene.add(knot);
    const haloGeometry = new THREE.TorusGeometry(3.0, 0.008, 8, 160);
    const haloMaterial = new THREE.MeshBasicMaterial({ color: 0x9a8cff, transparent: true, opacity: 0.38 });
    const halo = new THREE.Mesh(haloGeometry, haloMaterial);
    halo.rotation.x = Math.PI / 2.3;
    halo.rotation.y = Math.PI / 5;
    scene.add(halo);
    scene.add(new THREE.PointLight(0x777bff, 18, 30));
    const light = new THREE.PointLight(0x22d3ee, 12, 25);
    light.position.set(4, 3, 4); scene.add(light);
    const starsGeo = new THREE.BufferGeometry();
    const positions = [];
    for (let i=0; i<450; i++) positions.push((Math.random()-.5)*18,(Math.random()-.5)*12,(Math.random()-.5)*9);
    starsGeo.setAttribute('position', new THREE.Float32BufferAttribute(positions,3));
    const stars = new THREE.Points(starsGeo, new THREE.PointsMaterial({color:0x9ba8ff,size:.018,transparent:true,opacity:.8}));
    scene.add(stars);
    let frame;
    const animate = () => {
      frame = requestAnimationFrame(animate);
      orb.rotation.x += 0.0018; orb.rotation.y += 0.0025;
      inner.rotation.x -= 0.001; inner.rotation.y += 0.003;
      knot.rotation.z += 0.0012; knot.rotation.y -= 0.0008;
      halo.rotation.z -= 0.0007;
      stars.rotation.y += 0.00015;
      renderer.render(scene,camera);
    };
    animate();
    const resize = () => {
      if (!host) return;
      camera.aspect = host.clientWidth / host.clientHeight;
      camera.updateProjectionMatrix();
      renderer.setSize(host.clientWidth,host.clientHeight);
    };
    window.addEventListener('resize',resize);
    return () => {
      cancelAnimationFrame(frame); window.removeEventListener('resize',resize);
      geometry.dispose(); material.dispose(); knotGeometry.dispose(); knotMaterial.dispose(); haloGeometry.dispose(); haloMaterial.dispose(); inner.geometry.dispose(); inner.material.dispose(); starsGeo.dispose(); renderer.dispose();
      if (host.contains(renderer.domElement)) host.removeChild(renderer.domElement);
    };
  },[]);
  return <div className="scene" ref={mount} aria-hidden="true" />;
}
