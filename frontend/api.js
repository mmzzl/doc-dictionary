// 后端地址：部署在 Ubuntu 上时改成服务器 IP
// 可在「我的」或启动时动态改，这里用常量方便先跑通
let BASE = 'http://127.0.0.1:8000'

function request(path, options = {}) {
  return new Promise((resolve, reject) => {
    uni.request({
      url: BASE + path,
      method: options.method || 'GET',
      data: options.data,
      header: options.header || {},
      success: (res) => {
        if (res.statusCode >= 200 && res.statusCode < 300) resolve(res.data)
        else reject(new Error((res.data && res.data.detail) || ('HTTP ' + res.statusCode)))
      },
      fail: (err) => reject(new Error(err.errMsg || '网络错误'))
    })
  })
}

export function search(q, bookId, limit = 20, mode = 'keyword', alpha = 0.5, rerank = false) {
  let url = '/api/search?q=' + encodeURIComponent(q) + '&limit=' + limit + '&mode=' + mode
  url += '&alpha=' + alpha + '&rerank=' + (rerank ? 'true' : 'false')
  if (bookId) url += '&book_id=' + bookId
  return request(url)
}
export function vectorStatus() { return request('/api/vector/status') }
export function getBooks() { return request('/api/books') }
export function getEntry(id) { return request('/api/entry/' + id) }
export function delBook(id) { return request('/api/books/' + id, { method: 'DELETE' }) }
export function importUrl(data) { return request('/api/import/url', { method: 'POST', data }) }
export function suggest(prefix) { return request('/api/suggest?prefix=' + encodeURIComponent(prefix)) }
export function setBase(url) { BASE = url }
export function getBase() { return BASE }
