import {defineConfig} from 'vite';
export default defineConfig({base:'/refine/',server:{proxy:{'/api':{target:'http://127.0.0.1:8766',changeOrigin:false}}},build:{sourcemap:false}});
