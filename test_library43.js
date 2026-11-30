const assert=require('node:assert/strict');const F=require('./library43.js');
const m={source:'steam',id:'292030',name:'Game',year:2015,poster:'https://example.com/p.jpg',genres:['RPG'],links:{bad:'javascript:alert(1)'}};
const library=F.clean({wheel:false,favorite:true,meta:m});assert.equal(library.wheel,false);assert.equal(library.meta.links.bad,undefined);assert.equal(library.meta.genres[0],'RPG');
const x={id:'a',name:'Game',game:{appId:'292030'},library};assert.equal(F.find([x],m,'games'),x);
const original={seasons:[{id:'keep',name:'Сезон 1',seen:5,total:10}],moments:[{season:'keep',name:'Secret'}]};const merged=F.mergeSeasons(original,{seasons:[{number:1,name:'Сезон 1',total:12},{number:2,name:'Сезон 2',total:8}]});assert.equal(merged.seasons[0].id,'keep');assert.equal(merged.seasons[0].seen,5);assert.equal(merged.seasons[0].total,12);assert.equal(merged.seasons[1].seen,0);assert.equal(merged.moments[0].season,'keep');
const s={categories:{series:{items:[]}},ratings:[{id:'r',category:'series',name:'Show',tier:2}]};F.attachRatings(s);assert.equal(s.categories.series.items.length,1);assert.equal(s.categories.series.items[0].library.wheel,false);F.attachRatings(s);assert.equal(s.categories.series.items.length,1);assert.equal(s.ratings[0].itemId,'rating-r');
console.log('Great Library client helpers passed: metadata, identity, season merge, rating migration');
