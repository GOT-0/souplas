/** @type {import('next').NextConfig} */
const config = {
  turbopack: { root: process.cwd() },
  experimental: { serverActions: { bodySizeLimit: '11mb' } },
  async redirects() {
    return [{ source: '/', destination: '/fr', permanent: false }]
  },
}

export default config
