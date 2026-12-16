FROM php:8.2-apache@sha256:b984866993ba8189f1df9f4fc4a09be9ad7603fd27b20e42a693c830f751f98d
WORKDIR /var/www/html
COPY assets ./assets
COPY assets ./public/assets
COPY public/index.php ./public/index.php
COPY index.php config.php ./
COPY src ./src
COPY views ./views
COPY scripts/*.php ./scripts/
COPY docker/entrypoint.sh /usr/local/bin/lums-entrypoint
COPY docker/php.ini /usr/local/etc/php/conf.d/lums.ini
COPY docker/servername.conf /etc/apache2/conf-available/lums-servername.conf
COPY deploy/lan/site.conf /etc/apache2/sites-available/000-default.conf
RUN chmod +x /usr/local/bin/lums-entrypoint && mkdir -p storage/sessions && chown -R www-data:www-data storage \
    && a2enconf lums-servername && a2enmod ssl headers && php -r 'exit(extension_loaded("pdo_sqlite")?0:1);'
ENTRYPOINT ["lums-entrypoint"]
CMD ["apache2-foreground"]
