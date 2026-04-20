import * as THREE from 'three'

const PARTICLE_COUNT = 120
const LINK_DISTANCE = 18
const MAX_SEGMENTS = 900
const BOUNDS = { x: 75, y: 48, z: 30 }

export function initBg() {
  const canvas = document.getElementById('bg')
  if (!canvas) return

  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  renderer.setSize(window.innerWidth, window.innerHeight)

  const scene = new THREE.Scene()
  const camera = new THREE.PerspectiveCamera(60, window.innerWidth / window.innerHeight, 0.1, 300)
  camera.position.z = 65

  const positions = new Float32Array(PARTICLE_COUNT * 3)
  const velocities = []

  for (let index = 0; index < PARTICLE_COUNT; index += 1) {
    positions[index * 3] = (Math.random() - 0.5) * BOUNDS.x * 2
    positions[index * 3 + 1] = (Math.random() - 0.5) * BOUNDS.y * 2
    positions[index * 3 + 2] = (Math.random() - 0.5) * BOUNDS.z * 2
    velocities.push({
      x: (Math.random() - 0.5) * 0.045,
      y: (Math.random() - 0.5) * 0.045,
    })
  }

  const pointGeometry = new THREE.BufferGeometry()
  pointGeometry.setAttribute('position', new THREE.BufferAttribute(positions, 3))

  const pointMaterial = new THREE.PointsMaterial({
    color: 0xc44dff,
    size: 0.75,
    transparent: true,
    opacity: 0.9,
  })

  scene.add(new THREE.Points(pointGeometry, pointMaterial))

  const linePositions = new Float32Array(MAX_SEGMENTS * 6)
  const lineColors = new Float32Array(MAX_SEGMENTS * 6)
  const lineGeometry = new THREE.BufferGeometry()
  lineGeometry.setAttribute('position', new THREE.BufferAttribute(linePositions, 3))
  lineGeometry.setAttribute('color', new THREE.BufferAttribute(lineColors, 3))
  scene.add(
    new THREE.LineSegments(
      lineGeometry,
      new THREE.LineBasicMaterial({ vertexColors: true, transparent: true }),
    ),
  )

  const color = new THREE.Color()
  let mouseX = 0
  let mouseY = 0

  window.addEventListener('mousemove', event => {
    mouseX = (event.clientX / window.innerWidth - 0.5) * 2
    mouseY = (event.clientY / window.innerHeight - 0.5) * 2
  })

  function tick() {
    requestAnimationFrame(tick)

    for (let index = 0; index < PARTICLE_COUNT; index += 1) {
      positions[index * 3] += velocities[index].x
      positions[index * 3 + 1] += velocities[index].y

      if (Math.abs(positions[index * 3]) > BOUNDS.x) velocities[index].x *= -1
      if (Math.abs(positions[index * 3 + 1]) > BOUNDS.y) velocities[index].y *= -1
    }

    pointGeometry.attributes.position.needsUpdate = true

    let segmentIndex = 0
    for (let left = 0; left < PARTICLE_COUNT && segmentIndex < MAX_SEGMENTS; left += 1) {
      for (let right = left + 1; right < PARTICLE_COUNT && segmentIndex < MAX_SEGMENTS; right += 1) {
        const dx = positions[left * 3] - positions[right * 3]
        const dy = positions[left * 3 + 1] - positions[right * 3 + 1]
        const dz = positions[left * 3 + 2] - positions[right * 3 + 2]
        const distance = Math.sqrt(dx * dx + dy * dy + dz * dz)

        if (distance >= LINK_DISTANCE) continue

        const alpha = 1 - distance / LINK_DISTANCE
        linePositions[segmentIndex * 6] = positions[left * 3]
        linePositions[segmentIndex * 6 + 1] = positions[left * 3 + 1]
        linePositions[segmentIndex * 6 + 2] = positions[left * 3 + 2]
        linePositions[segmentIndex * 6 + 3] = positions[right * 3]
        linePositions[segmentIndex * 6 + 4] = positions[right * 3 + 1]
        linePositions[segmentIndex * 6 + 5] = positions[right * 3 + 2]

        color.setHSL(0.79, 1, 0.55)
        lineColors[segmentIndex * 6] = lineColors[segmentIndex * 6 + 3] = color.r * alpha
        lineColors[segmentIndex * 6 + 1] = lineColors[segmentIndex * 6 + 4] = color.g * alpha
        lineColors[segmentIndex * 6 + 2] = lineColors[segmentIndex * 6 + 5] = color.b * alpha
        segmentIndex += 1
      }
    }

    lineGeometry.setDrawRange(0, segmentIndex * 2)
    lineGeometry.attributes.position.needsUpdate = true
    lineGeometry.attributes.color.needsUpdate = true

    camera.position.x += (mouseX * 7 - camera.position.x) * 0.022
    camera.position.y += (-mouseY * 4 - camera.position.y) * 0.022
    camera.lookAt(scene.position)

    renderer.render(scene, camera)
  }

  tick()

  window.addEventListener('resize', () => {
    camera.aspect = window.innerWidth / window.innerHeight
    camera.updateProjectionMatrix()
    renderer.setSize(window.innerWidth, window.innerHeight)
  })
}
