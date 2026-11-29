<template>
  <view class="page search-page">
    <view class="hero">
      <view class="hero-title">文档字典</view>
      <view class="hero-sub">输入关键词，直接查词条 · 支持任意导入的书籍</view>
    </view>

    <view class="search-bar">
      <input class="search-input" v-model="keyword" placeholder="例如：怎么限制上传大小" confirm-type="search" @confirm="doSearch" />
      <text class="search-btn" @tap="doSearch">查询</text>
    </view>

    <view class="mode-row">
      <text v-for="m in modes" :key="m.value" class="mode-btn" :class="{active: mode === m.value}" @tap="switchMode(m.value)">
        {{ m.label }}
      </text>
      <text class="rerank-btn" :class="{active: useRerank}" @tap="toggleRerank">精排{{ useRerank ? '✓' : '' }}</text>
    </view>

    <view class="alpha-row" v-if="mode === 'hybrid'">
      <text class="alpha-label">关键词</text>
      <slider class="alpha-slider" :value="alphaPercent" :min="0" :max="100" show-value @change="onAlphaChange" activeColor="#2b5cff" />
      <text class="alpha-label">语义</text>
    </view>

    <view class="filter-row" v-if="books.length > 1">
      <text class="filter-label" @tap="togglePicker">范围：{{ scopeName }} ▾</text>
    </view>
    <view class="picker" v-if="showPicker">
      <view class="picker-item" :class="{active: currentBook === 0}" @tap="pickBook(0)">全部书籍</view>
      <view class="picker-item" v-for="b in books" :key="b.id" :class="{active: currentBook === b.id}" @tap="pickBook(b.id)">
        {{ b.name }} ({{ b.entry_count }})
      </view>
    </view>

    <view class="history" v-if="!searched && history.length">
      <text class="section-title">最近查询</text>
      <view class="tag-wrap">
        <text class="tag" v-for="(h, i) in history" :key="i" @tap="searchWith(h)">{{ h }}</text>
      </view>
    </view>

    <view class="result-meta" v-if="searched">
      <text>找到 {{ results.length }} 条结果</text>
    </view>

    <view class="result-list">
      <view class="result-card" v-for="r in results" :key="r.book_id + '-' + r.id" @tap="openDetail(r)">
        <view class="card-head">
          <text class="card-title">{{ r.title }}</text>
          <text class="card-book">{{ r.book_name }}</text>
        </view>
        <rich-text class="card-snippet" :nodes="r.snippet"></rich-text>
        <view class="card-foot">
          <text class="card-score" v-if="mode !== 'keyword'">相似度 {{ (r.score * 100).toFixed(1) }}%</text>
          <text class="card-url" v-if="r.url">{{ r.url }}</text>
        </view>
      </view>
    </view>

    <view class="empty" v-if="searched && !results.length && !loading">
      <text>没有找到相关词条，换个关键词试试</text>
    </view>
    <view class="loading" v-if="loading"><text>查询中…</text></view>
  </view>
</template>

<script>
import { search, getBooks, vectorStatus } from '../../api.js'

const HISTORY_KEY = 'dict_search_history'
const BOOK_KEY = 'dict_current_book'
const MODE_KEY = 'dict_search_mode'
const ALPHA_KEY = 'dict_search_alpha'
const RERANK_KEY = 'dict_use_rerank'

export default {
  data() {
    return {
      keyword: '',
      results: [],
      books: [],
      currentBook: 0,
      showPicker: false,
      searched: false,
      loading: false,
      history: [],
      mode: 'keyword',
      alpha: 0.5,
      useRerank: false,
      vectorReady: false,
      modes: [
        { value: 'keyword', label: '关键词' },
        { value: 'semantic', label: '语义' },
        { value: 'hybrid', label: '混合' }
      ]
    }
  },
  computed: {
    alphaPercent() { return Math.round(this.alpha * 100) },
    scopeName() {
      if (!this.currentBook) return '全部书籍'
      const b = this.books.find(x => x.id === this.currentBook)
      return b ? b.name : '全部书籍'
    }
  },
  onLoad() {
    try {
      this.history = uni.getStorageSync(HISTORY_KEY) || []
      this.currentBook = uni.getStorageSync(BOOK_KEY) || 0
      this.mode = uni.getStorageSync(MODE_KEY) || 'keyword'
      const a = uni.getStorageSync(ALPHA_KEY)
      this.alpha = (a === '' || a === null || a === undefined) ? 0.5 : Number(a)
      this.useRerank = !!uni.getStorageSync(RERANK_KEY)
    } catch (e) {}
    this.loadBooks()
    this.checkVector()
  },
  methods: {
    async loadBooks() {
      try {
        const data = await getBooks()
        this.books = data.books || []
      } catch (e) {}
    },
    async checkVector() {
      try {
        const s = await vectorStatus()
        this.vectorReady = s.available && s.index_exists
      } catch (e) { this.vectorReady = false }
    },
    switchMode(m) {
      if (m !== 'keyword' && !this.vectorReady) {
        uni.showToast({ icon: 'none', title: '语义索引未就绪，请先在后端构建' })
        return
      }
      this.mode = m
      try { uni.setStorageSync(MODE_KEY, m) } catch (e) {}
      if (this.searched) this.doSearch()
    },
    toggleRerank() {
      if (!this.vectorReady) {
        uni.showToast({ icon: 'none', title: '精排需要语义模型就绪' })
        return
      }
      this.useRerank = !this.useRerank
      try { uni.setStorageSync(RERANK_KEY, this.useRerank) } catch (e) {}
      if (this.searched) this.doSearch()
    },
    onAlphaChange(e) {
      this.alpha = e.detail.value / 100
      try { uni.setStorageSync(ALPHA_KEY, this.alpha) } catch (err) {}
      if (this.searched) this.doSearch()
    },
    togglePicker() { this.showPicker = !this.showPicker },
    pickBook(id) {
      this.currentBook = id
      this.showPicker = false
      try { uni.setStorageSync(BOOK_KEY, id) } catch (e) {}
      if (this.searched) this.doSearch()
    },
    searchWith(k) { this.keyword = k; this.doSearch() },
    async doSearch() {
      const q = this.keyword.trim()
      if (!q) return
      this.loading = true
      this.searched = true
      uni.showLoading({ title: '查询中' })
      try {
        const data = await search(q, this.currentBook, 20, this.mode, this.alpha, this.useRerank)
        this.results = data.results || []
        this.history = [q, ...this.history.filter(h => h !== q)].slice(0, 10)
        try { uni.setStorageSync(HISTORY_KEY, this.history) } catch (e) {}
      } catch (e) {
        uni.showToast({ icon: 'none', title: e.message || '查询失败' })
        this.results = []
      } finally {
        uni.hideLoading()
        this.loading = false
      }
    },
    openDetail(r) {
      uni.navigateTo({ url: '/pages/detail/detail?id=' + r.id })
    }
  }
}
</script>

<style scoped>
.search-page { padding: 0 24rpx 40rpx; }
.hero { padding: 48rpx 0 32rpx; }
.hero-title { font-size: 48rpx; font-weight: 700; color: #1a1d24; }
.hero-sub { font-size: 24rpx; color: #8a8f99; margin-top: 12rpx; }
.search-bar { display: flex; align-items: center; background: #fff; border-radius: 16rpx; padding: 8rpx 8rpx 8rpx 24rpx; box-shadow: 0 4rpx 20rpx rgba(0,0,0,0.04); }
.search-input { flex: 1; height: 72rpx; font-size: 28rpx; }
.search-btn { background: #2b5cff; color: #fff; font-size: 28rpx; padding: 18rpx 36rpx; border-radius: 12rpx; }
.mode-row { display: flex; margin-top: 20rpx; }
.mode-btn { font-size: 24rpx; color: #6b7280; background: #fff; padding: 12rpx 28rpx; border-radius: 8rpx; margin-right: 12rpx; border: 1rpx solid #e5e7eb; }
.mode-btn.active { background: #2b5cff; color: #fff; border-color: #2b5cff; }
.rerank-btn { font-size: 24rpx; color: #7c3aed; background: #f5f3ff; padding: 12rpx 20rpx; border-radius: 8rpx; margin-left: auto; border: 1rpx solid #ddd6fe; }
.rerank-btn.active { background: #7c3aed; color: #fff; border-color: #7c3aed; }
.alpha-row { display: flex; align-items: center; margin-top: 16rpx; background: #fff; border-radius: 12rpx; padding: 8rpx 20rpx; }
.alpha-label { font-size: 22rpx; color: #8a8f99; white-space: nowrap; }
.alpha-slider { flex: 1; margin: 0 12rpx; }
.filter-row { margin-top: 24rpx; }
.filter-label { font-size: 24rpx; color: #2b5cff; }
.picker { margin-top: 12rpx; background: #fff; border-radius: 12rpx; padding: 8rpx 16rpx; }
.picker-item { padding: 16rpx 0; font-size: 26rpx; color: #333; border-bottom: 1rpx solid #f0f0f0; }
.picker-item.active { color: #2b5cff; font-weight: 600; }
.section-title { font-size: 24rpx; color: #8a8f99; }
.history { margin-top: 32rpx; }
.tag-wrap { display: flex; flex-wrap: wrap; margin-top: 16rpx; }
.tag { background: #e8edff; color: #2b5cff; font-size: 24rpx; padding: 10rpx 20rpx; border-radius: 8rpx; margin: 0 16rpx 16rpx 0; }
.result-meta { margin: 32rpx 0 16rpx; font-size: 24rpx; color: #8a8f99; }
.result-card { background: #fff; border-radius: 16rpx; padding: 24rpx; margin-bottom: 16rpx; box-shadow: 0 4rpx 16rpx rgba(0,0,0,0.03); }
.card-head { display: flex; justify-content: space-between; align-items: center; }
.card-title { font-size: 30rpx; font-weight: 600; color: #1a1d24; flex: 1; }
.card-book { font-size: 20rpx; color: #2b5cff; background: #eef2ff; padding: 4rpx 12rpx; border-radius: 6rpx; margin-left: 12rpx; }
.card-snippet { display: block; font-size: 26rpx; color: #555; line-height: 1.6; margin-top: 16rpx; }
.card-foot { margin-top: 12rpx; display: flex; align-items: center; }
.card-score { font-size: 20rpx; color: #16a34a; background: #f0fdf4; padding: 4rpx 12rpx; border-radius: 6rpx; margin-right: 12rpx; }
.card-url { font-size: 20rpx; color: #a0a4ad; word-break: break-all; flex: 1; }
.empty { text-align: center; color: #8a8f99; font-size: 26rpx; padding: 80rpx 0; }
.loading { text-align: center; color: #8a8f99; font-size: 26rpx; padding: 40rpx 0; }
</style>
