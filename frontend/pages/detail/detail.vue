<template>
  <view class="page detail-page">
    <view class="d-head">
      <text class="d-title">{{ entry.title }}</text>
      <text class="d-book" v-if="entry.book_name">来自《{{ entry.book_name }}》</text>
    </view>
    <view class="d-body">
      <text class="d-content" user-select>{{ entry.content }}</text>
    </view>
    <view class="d-link" v-if="entry.url">
      <text class="link-label">原文链接</text>
      <text class="link-url" @tap="copyUrl">{{ entry.url }}</text>
    </view>
  </view>
</template>

<script>
import { getEntry } from '../../api.js'
export default {
  data() { return { entry: {} } },
  onLoad(opts) { this.load(opts.id) },
  methods: {
    async load(id) {
      try { this.entry = await getEntry(id) }
      catch (e) { uni.showToast({ icon: 'none', title: '加载失败' }) }
    },
    copyUrl() {
      uni.setClipboardData({ data: this.entry.url, success: () => uni.showToast({ title: '已复制' }) })
    }
  }
}
</script>

<style scoped>
.detail-page { padding: 28rpx 24rpx 60rpx; }
.d-title { font-size: 38rpx; font-weight: 700; color: #1a1d24; line-height: 1.4; }
.d-book { display: block; font-size: 22rpx; color: #8a8f99; margin-top: 12rpx; }
.d-body { background: #fff; border-radius: 16rpx; padding: 28rpx; margin-top: 28rpx; }
.d-content { font-size: 28rpx; color: #333; line-height: 1.9; white-space: pre-wrap; word-break: break-all; }
.d-link { margin-top: 28rpx; padding: 24rpx; background: #fff; border-radius: 16rpx; }
.link-label { display: block; font-size: 22rpx; color: #8a8f99; margin-bottom: 10rpx; }
.link-url { font-size: 24rpx; color: #2b5cff; word-break: break-all; }
</style>
