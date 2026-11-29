<template>
  <view class="page books-page">
    <view class="hero">
      <view class="hero-title">书籍管理</view>
      <view class="hero-sub">导入任意文档站或 md/txt，导入后即可查询</view>
    </view>

    <view class="import-card">
      <text class="card-label">从文档站 URL 导入</text>
      <input class="input" v-model="url" placeholder="https://gin-gonic.com/zh-cn/docs/" />
      <input class="input" v-model="bookName" placeholder="书名（可选，默认取网址末段）" />
      <view class="btn-row">
        <text class="btn" @tap="doImportUrl">导入网址</text>
      </view>
      <text class="hint">适配 Starlight / Docusaurus 等文档站，自动抓取同目录页面</text>
    </view>

    <view class="import-card">
      <text class="card-label">从本地 md / txt 导入</text>
      <view class="btn-row">
        <text class="btn btn-ghost" @tap="chooseFile">选择文件导入</text>
      </view>
      <text class="hint">按 # 标题自动切成词条</text>
    </view>

    <view class="section-title">已有书籍 ({{ books.length }})</view>
    <view class="book-card" v-for="b in books" :key="b.id">
      <view class="book-info">
        <text class="book-name">{{ b.name }}</text>
        <text class="book-meta">{{ b.entry_count }} 条 · {{ b.source || '本地文件' }}</text>
      </view>
      <text class="book-del" @tap="remove(b)">删除</text>
    </view>

    <view class="config-card">
      <text class="card-label">后端地址</text>
      <input class="input" v-model="serverUrl" placeholder="http://192.168.1.10:8000" />
      <view class="btn-row"><text class="btn btn-ghost" @tap="saveServer">保存地址</text></view>
    </view>
  </view>
</template>

<script>
import { getBooks, delBook, importUrl, getBase, setBase } from '../../api.js'

const SERVER_KEY = 'dict_server_url'
export default {
  data() { return { books: [], url: '', bookName: '', serverUrl: '' } },
  onLoad() {
    // 恢复上次保存的后端地址（App 重启后仍生效）
    try {
      const saved = uni.getStorageSync(SERVER_KEY)
      if (saved) setBase(saved)
    } catch (e) {}
    this.serverUrl = getBase()
    this.loadBooks()
  },
  onShow() { this.loadBooks() },
  methods: {
    async loadBooks() {
      try { const d = await getBooks(); this.books = d.books || [] }
      catch (e) { uni.showToast({ icon: 'none', title: '后端未连接' }) }
    },
    async doImportUrl() {
      if (!this.url.trim()) return
      uni.showLoading({ title: '抓取中，请稍候' })
      try {
        const r = await importUrl({ url: this.url.trim(), name: this.bookName.trim() || null, max_pages: 300 })
        uni.showToast({ icon: 'none', title: '导入 ' + r.entries + ' 条' })
        this.url = ''
        this.bookName = ''
        this.loadBooks()
      } catch (e) { uni.showToast({ icon: 'none', title: e.message || '导入失败' }) }
      finally { uni.hideLoading() }
    },
    chooseFile() {
      // #ifdef H5
      uni.chooseFile({ count: 1, type: 'all', success: (res) => this.upload(res.tempFiles[0]) })
      // #endif
      // #ifndef H5
      uni.chooseMessageFile({ count: 1, type: 'file', success: (res) => this.upload(res.tempFiles[0]) })
      // #endif
    },
    upload(file) {
      uni.uploadFile({
        url: getBase() + '/api/import/file',
        filePath: file.path,
        name: 'file',
        success: (res) => {
          uni.showToast({ icon: 'none', title: '导入完成' })
          this.loadBooks()
        },
        fail: () => uni.showToast({ icon: 'none', title: '上传失败' })
      })
    },
    remove(b) {
      uni.showModal({
        title: '确认删除', content: '删除《' + b.name + '》及其全部词条？',
        success: async (r) => {
          if (r.confirm) { await delBook(b.id); this.loadBooks() }
        }
      })
    },
    saveServer() {
      setBase(this.serverUrl.trim())
      try { uni.setStorageSync(SERVER_KEY, this.serverUrl.trim()) } catch (e) {}
      uni.showToast({ title: '已保存' })
    }
  }
}
</script>

<style scoped>
.books-page { padding: 0 24rpx 60rpx; }
.hero { padding: 40rpx 0 28rpx; }
.hero-title { font-size: 44rpx; font-weight: 700; color: #1a1d24; }
.hero-sub { font-size: 24rpx; color: #8a8f99; margin-top: 8rpx; }
.import-card { background: #fff; border-radius: 16rpx; padding: 24rpx; margin-bottom: 20rpx; }
.card-label { display: block; font-size: 26rpx; font-weight: 600; color: #1a1d24; margin-bottom: 16rpx; }
.input { height: 72rpx; background: #f7f8fc; border-radius: 10rpx; padding: 0 20rpx; font-size: 24rpx; margin-bottom: 12rpx; }
.btn-row { display: flex; margin-top: 8rpx; }
.btn { background: #2b5cff; color: #fff; font-size: 26rpx; padding: 16rpx 40rpx; border-radius: 10rpx; }
.btn-ghost { background: #eef2ff; color: #2b5cff; }
.hint { display: block; font-size: 20rpx; color: #a0a4ad; margin-top: 12rpx; }
.section-title { font-size: 26rpx; font-weight: 600; margin: 32rpx 0 16rpx; color: #1a1d24; }
.book-card { display: flex; align-items: center; justify-content: space-between; background: #fff; border-radius: 14rpx; padding: 22rpx 24rpx; margin-bottom: 12rpx; }
.book-name { font-size: 28rpx; font-weight: 600; color: #1a1d24; }
.book-meta { display: block; font-size: 22rpx; color: #8a8f99; margin-top: 8rpx; word-break: break-all; }
.book-del { font-size: 24rpx; color: #e05a5a; padding: 10rpx 20rpx; }
.config-card { background: #fff; border-radius: 16rpx; padding: 24rpx; margin-top: 32rpx; }
</style>
